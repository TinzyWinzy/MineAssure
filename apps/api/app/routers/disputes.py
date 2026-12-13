"""Contractor dispute register and state transitions.

A dispute records a disagreement about an invoice line and how it was handled.
It never changes an approved amount by itself. Resolving it is a documented
human act, not an automatic adjustment.
"""

import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import Field
from sqlalchemy.orm import Session

from app.attestation import canonical_payload
from app.auth import get_current_user
from app.db import get_db
from app.http_digest import digest_fields
from app.models import (
    Approval,
    AuditEvent,
    Dispute,
    EvidenceAllocation,
    Finding,
    Invoice,
    InvoiceLine,
    ReconciliationLineResult,
    ReconciliationRun,
    Reversal,
    WorkRecord,
)
from app.routers.domain import Scoped, StrictModel, Text
from app.services.access import audit, fields, scope

router = APIRouter(tags=["disputes"])

TRANSITIONS: dict[str, set[str]] = {
    "open": {"evidence_requested", "under_review", "escalated", "withdrawn"},
    "evidence_requested": {"under_review", "escalated", "withdrawn"},
    "under_review": {"resolved", "escalated", "withdrawn"},
    "escalated": {"under_review", "resolved", "withdrawn"},
    "resolved": set(),
    "withdrawn": set(),
}

TRANSITION_ROLES: dict[str, tuple[str, ...]] = {
    "evidence_requested": ("ap_analyst", "finance_approver", "tenant_admin"),
    "under_review": ("ap_analyst", "finance_approver", "tenant_admin"),
    "escalated": ("finance_approver", "tenant_admin"),
    "resolved": ("finance_approver", "tenant_admin"),
    "withdrawn": ("finance_approver", "tenant_admin"),
}


class DisputeIn(Scoped):
    invoice_line_id: Text
    counterparty: Text
    grounds: str = Field(min_length=3, max_length=4000)
    amount: Decimal = Field(
        gt=0,
        le=Decimal(1000000),
        max_digits=18,
        decimal_places=2,
        allow_inf_nan=False,
    )
    due_at: datetime | None = None


class DisputeTransitionIn(StrictModel):
    status: Literal[
        "evidence_requested", "under_review", "escalated", "resolved", "withdrawn"
    ]
    resolution: str | None = Field(default=None, max_length=4000)
    expected_revision: int = Field(ge=1)


def _context(
    db: Session, dispute: Dispute
) -> tuple[InvoiceLine | None, Invoice | None]:
    line = db.get(InvoiceLine, dispute.invoice_line_id)
    invoice = db.get(Invoice, line.invoice_id) if line else None
    return line, invoice


def _out(dispute: Dispute, line: InvoiceLine | None, invoice: Invoice | None) -> dict:
    return {
        **fields(
            dispute,
            "id",
            "invoice_line_id",
            "counterparty",
            "grounds",
            "amount",
            "currency",
            "status",
            "resolution",
            "opened_by",
            "opened_at",
            "due_at",
            "resolved_at",
            "revision",
        ),
        "work_code": line.work_code if line else None,
        "invoice_id": invoice.id if invoice else None,
        "supplier_invoice_no": invoice.supplier_invoice_no if invoice else None,
        "invoiced_amount": str(line.amount) if line else None,
    }


@router.post("/disputes")
def create_dispute(
    body: DisputeIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(
        db,
        user,
        body.org_id,
        body.site_id,
        "ap_analyst",
        "finance_approver",
        "tenant_admin",
    )
    line = db.get(InvoiceLine, body.invoice_line_id)
    invoice = db.get(Invoice, line.invoice_id) if line else None
    if (
        line is None
        or invoice is None
        or (invoice.org_id, invoice.site_id) != (body.org_id, body.site_id)
    ):
        raise HTTPException(404, "Invoice line not found")
    if body.amount > line.amount:
        raise HTTPException(422, "Dispute amount cannot exceed the invoice line amount")
    dispute = Dispute(
        org_id=body.org_id,
        site_id=body.site_id,
        invoice_line_id=line.id,
        counterparty=body.counterparty,
        grounds=body.grounds,
        amount=body.amount,
        currency=invoice.currency,
        status="open",
        opened_by=user.id,
        due_at=body.due_at,
    )
    db.add(dispute)
    db.flush()
    audit(
        db,
        user,
        dispute,
        "dispute.opened",
        {
            "invoice_line_id": line.id,
            "amount": str(body.amount),
            "grounds": body.grounds,
        },
    )
    db.commit()
    return _out(dispute, line, invoice)


@router.get("/disputes")
def disputes(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    rows = (
        db.query(Dispute, InvoiceLine, Invoice)
        .join(InvoiceLine, InvoiceLine.id == Dispute.invoice_line_id)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .filter(Dispute.org_id == org_id, Dispute.site_id == site_id)
        .order_by(Dispute.opened_at.desc())
        .limit(200)
        .all()
    )
    return [_out(dispute, line, invoice) for dispute, line, invoice in rows]


@router.get("/disputes/{dispute_id}")
def dispute(
    dispute_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(Dispute, dispute_id)
    if row is None:
        raise HTTPException(404, "Dispute not found")
    scope(db, user, row.org_id, row.site_id)
    line, invoice = _context(db, row)
    return _out(row, line, invoice)


@router.post("/disputes/{dispute_id}/transition")
def transition_dispute(
    dispute_id: str,
    body: DisputeTransitionIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dispute_row = db.query(Dispute).filter_by(id=dispute_id).with_for_update().first()
    if dispute_row is None:
        raise HTTPException(404, "Dispute not found")
    scope(
        db,
        user,
        dispute_row.org_id,
        dispute_row.site_id,
        *TRANSITION_ROLES[body.status],
    )
    if body.expected_revision != dispute_row.revision:
        raise HTTPException(409, "Stale dispute revision; refresh before deciding")
    if body.status not in TRANSITIONS.get(dispute_row.status, set()):
        raise HTTPException(
            409, f"Cannot move a dispute from {dispute_row.status} to {body.status}"
        )
    resolution = body.resolution.strip() if body.resolution else None
    if body.status == "resolved" and (not resolution or len(resolution) < 3):
        raise HTTPException(422, "A resolution reason is required to resolve a dispute")
    dispute_row.status = body.status
    dispute_row.revision += 1
    if resolution:
        dispute_row.resolution = resolution
    if body.status == "resolved":
        dispute_row.resolved_at = datetime.now(UTC)
    audit(
        db,
        user,
        dispute_row,
        f"dispute.{body.status}",
        {"resolution": resolution, "revision": dispute_row.revision},
    )
    db.commit()
    line, invoice = _context(db, dispute_row)
    return _out(dispute_row, line, invoice)


def _record(row) -> dict:
    return fields(row, *[column.name for column in row.__table__.columns])


def _ids(rows) -> list[str]:
    return [row.id for row in rows]


@router.get("/disputes/{dispute_id}/bundle")
def dispute_bundle(
    dispute_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """A deterministic, hashed evidence pack for one dispute.

    It carries the dispute, the invoice line, the contract pricing used, the
    attested evidence, the assessment, approvals, reversals and the audit
    trail. The hash covers the bundle before the hash field is added.
    """
    dispute_row = db.get(Dispute, dispute_id)
    if dispute_row is None:
        raise HTTPException(404, "Dispute not found")
    scope(db, user, dispute_row.org_id, dispute_row.site_id)
    line, invoice = _context(db, dispute_row)
    allocations = (
        db.query(EvidenceAllocation).filter_by(invoice_line_id=line.id).all()
        if line
        else []
    )
    work_records = [
        record
        for record in (
            db.get(WorkRecord, allocation.work_record_id) for allocation in allocations
        )
        if record is not None
    ]
    runs = (
        db.query(ReconciliationRun)
        .filter_by(invoice_id=invoice.id)
        .order_by(ReconciliationRun.started_at, ReconciliationRun.id)
        .all()
        if invoice
        else []
    )
    run_ids = _ids(runs)
    results = (
        db.query(ReconciliationLineResult)
        .filter(
            ReconciliationLineResult.run_id.in_(run_ids),
            ReconciliationLineResult.invoice_line_id == line.id,
        )
        .order_by(ReconciliationLineResult.id)
        .all()
        if line and run_ids
        else []
    )
    findings = (
        db.query(Finding)
        .filter(Finding.run_id.in_(run_ids), Finding.invoice_line_id == line.id)
        .order_by(Finding.id)
        .all()
        if line and run_ids
        else []
    )
    approvals = (
        db.query(Approval)
        .filter_by(invoice_line_id=line.id)
        .order_by(Approval.id)
        .all()
        if line
        else []
    )
    approval_ids = _ids(approvals)
    reversals = (
        db.query(Reversal)
        .filter(Reversal.approval_id.in_(approval_ids))
        .order_by(Reversal.id)
        .all()
        if approval_ids
        else []
    )
    subjects = [dispute_row.id, *approval_ids, *[row.id for row in reversals]]
    if line:
        subjects.append(line.id)
    if invoice:
        subjects.append(invoice.id)
    events = (
        db.query(AuditEvent)
        .filter(AuditEvent.entity_id.in_(subjects))
        .order_by(AuditEvent.created_at, AuditEvent.id)
        .all()
    )
    payload = {
        "bundle_version": "1.1",
        "content_hash_alg": "sha256-jcs",
        "dispute": _out(dispute_row, line, invoice),
        "invoice": _record(invoice) if invoice else None,
        "invoice_line": _record(line) if line else None,
        "evidence_allocations": [_record(row) for row in allocations],
        "work_records": [_record(row) for row in work_records],
        "reconciliation_runs": [_record(row) for row in runs],
        "line_results": [_record(row) for row in results],
        "findings": [_record(row) for row in findings],
        "approvals": [_record(row) for row in approvals],
        "reversals": [_record(row) for row in reversals],
        "audit_events": [_record(row) for row in events],
    }
    canonical = canonical_payload(payload)
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    payload["content_hash"] = digest
    body = json.dumps(payload, indent=2, sort_keys=True, default=str)
    return Response(
        body,
        media_type="application/json",
        headers={
            "Content-Disposition": (
                f'attachment; filename="mineassure-dispute-{dispute_row.id}.json"'
            ),
            "X-Bundle-SHA256": digest,
            **digest_fields(body),
        },
    )
