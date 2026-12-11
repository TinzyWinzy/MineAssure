"""Scoped asynchronous reconciliation with durable input identity."""

import hashlib
import hmac
import json
import logging
from datetime import UTC
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.config import settings
from app.db import get_db
from app.models import Invoice, InvoiceLine, JobRun
from app.routers.domain import Scoped, Text
from app.services.access import audit, entity_scope, fields, scope

router = APIRouter(tags=["jobs"])


class ReconciliationJobIn(Scoped):
    invoice_id: Text
    idempotency_key: Text


def invoice_hash(db, invoice):
    data = {
        "invoice": fields(invoice, "id", "contract_id", "currency", "created_by"),
        "lines": [
            fields(
                line,
                "id",
                "line_no",
                "quantity",
                "unit_price",
                "amount",
                "service_date",
                "work_code",
                "work_reference",
                "unit",
            )
            for line in db.query(InvoiceLine)
            .filter_by(invoice_id=invoice.id)
            .order_by(InvoiceLine.line_no)
        ],
    }
    # ORM-created values and database round-trips can differ in numeric scale
    # and timezone representation while expressing the same immutable input.
    for line in data["lines"]:
        for name in ("quantity", "unit_price", "amount"):
            line[name] = format(Decimal(line[name]).quantize(Decimal("0.000001")), "f")
        if line["service_date"]:
            from datetime import datetime

            date = datetime.fromisoformat(line["service_date"])
            line["service_date"] = (
                date.replace(tzinfo=UTC).isoformat()
                if date.tzinfo is None
                else date.astimezone(UTC).isoformat()
            )
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def job_out(job):
    return {
        **fields(job, "id", "kind", "status", "attempts", "created_at", "completed_at"),
        "result": json.loads(job.result) if job.result and job.org_id else None,
    }


@router.post("/jobs/reconciliation", status_code=202)
def enqueue_reconciliation(
    body: ReconciliationJobIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, body.org_id, body.site_id, "ap_analyst")
    invoice = db.query(Invoice).filter_by(id=body.invoice_id).with_for_update().first()
    if not invoice or (invoice.org_id, invoice.site_id) != (body.org_id, body.site_id):
        raise HTTPException(404, "Invoice not found")
    prior = (
        db.query(JobRun)
        .filter_by(
            org_id=body.org_id,
            site_id=body.site_id,
            kind="reconciliation",
            idempotency_key=body.idempotency_key,
        )
        .first()
    )
    if prior:
        if json.loads(prior.payload)["invoice_id"] != invoice.id:
            raise HTTPException(
                409, "Idempotency key already belongs to another invoice"
            )
        return job_out(prior)
    # Different request keys for a still-pending invoice share the active job.
    active = (
        db.query(JobRun)
        .filter(
            JobRun.org_id == body.org_id,
            JobRun.site_id == body.site_id,
            JobRun.kind == "reconciliation",
            JobRun.status.in_(["queued", "running"]),
        )
        .all()
    )
    for job in active:
        if json.loads(job.payload)["invoice_id"] == invoice.id:
            return job_out(job)
    job = JobRun(
        org_id=body.org_id,
        site_id=body.site_id,
        created_by=user.id,
        kind="reconciliation",
        idempotency_key=body.idempotency_key,
        payload=json.dumps(
            {"invoice_id": invoice.id, "invoice_hash": invoice_hash(db, invoice)}
        ),
    )
    db.add(job)
    db.flush()
    audit(db, user, job, "job.queued", {"invoice_id": invoice.id})
    db.commit()
    return job_out(job)


@router.get("/jobs/{job_id}")
def get_job(job_id: str, user=Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.get(JobRun, job_id)
    if job and not job.org_id:
        raise HTTPException(404, "Job not found")
    scoped = entity_scope(db, user, job)
    # Serverless hosts have no durable worker. Optionally drain one job inline
    # so the UI's existing polling loop still completes the assessment.
    if (
        settings.worker_lazy
        and scoped is not None
        and scoped.get("status") in ("queued", "running")
    ):
        try:
            from app.worker import run_once

            run_once(only_job_id=job_id)
        except Exception:
            # Serverless has no durable worker, so a silent drain failure looks
            # like a job stuck on "running" in the UI. Log at warning level with
            # the traceback; the job stays queued and the next poll retries,
            # bounded by the worker's own attempt counter.
            logging.getLogger(__name__).warning(
                "inline reconciliation drain failed for %s", job_id, exc_info=True
            )
        db.expire_all()
        job = db.get(JobRun, job_id)
        if job and not job.org_id:
            raise HTTPException(404, "Job not found")
        scoped = entity_scope(db, user, job)
    return job_out(scoped)


def _cron_authorized(authorization: str | None, x_cron_secret: str | None) -> bool:
    """Accept the Vercel Cron Bearer form and the manual header form.

    Vercel Cron sends the secret as an Authorization Bearer header on a
    GET request. Operators calling the endpoint by hand use the
    X-Cron-Secret header. Both forms compare in constant time.
    """
    secret = settings.cron_secret or ""
    if x_cron_secret and hmac.compare_digest(x_cron_secret, secret):
        return True
    if authorization and authorization.startswith("Bearer "):
        token = authorization[len("Bearer ") :].strip()
        return hmac.compare_digest(token, secret)
    return False


@router.post("/jobs/process")
@router.get("/cron/process")
def process_jobs(
    job_id: str | None = None,
    authorization: str | None = Header(default=None),
    x_cron_secret: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """Drain at most one queued job. Intended for Vercel Cron or ops.

    GET exists because Vercel Cron only sends GET. Its path avoids the
    authenticated GET job route, which owns the process segment for GET
    polling. Production fails closed when no cron secret is configured,
    because an open drain endpoint on a public host lets anyone drive
    the worker.
    """
    if not settings.cron_secret:
        if settings.environment == "production":
            raise HTTPException(503, "Cron drain is not configured")
    elif not _cron_authorized(authorization, x_cron_secret):
        raise HTTPException(401, "Invalid cron secret")
    from app.worker import run_once

    processed = run_once(only_job_id=job_id)
    return {"processed": processed}
