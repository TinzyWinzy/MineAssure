"""Transactional persisted reconciliation, review and approved-only exports."""

import csv
import hashlib
import io
import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import Field
from sqlalchemy.orm import Session

from app.attestation import attestation_hash, canonical_payload
from app.auth import get_current_user
from app.crypto_sign import load_private_key, sign_payload
from app.currencies import amount_quantum, is_supported, to_minor
from app.db import get_db
from app.engine import (
    ContractVersionInput,
    InvoiceFingerprint,
    InvoiceLineInput,
    find_suspected_duplicate,
    reconcile_line,
    select_contract_version,
)
from app.http_digest import digest_fields
from app.models import (
    Approval,
    AuditEvent,
    Case,
    CaseComment,
    ContractVersion,
    Dispute,
    EvidenceAllocation,
    ExportBatch,
    ExportLine,
    Finding,
    Invoice,
    InvoiceLine,
    RateLine,
    ReconciliationLineResult,
    ReconciliationRun,
    Reversal,
    UserSigningKey,
    WorkRecord,
)
from app.proof_bundle import build_proof_bundle, iso_timestamp
from app.routers.domain import Scoped, StrictModel, Text, invoice_row, utc
from app.services.access import (
    audit,
    authorization_grants,
    effective_roles,
    entity_scope,
    fields,
    scope,
)
from app.services.allocation import allocated_quantity, reserve_allocation
from app.services.audit_log import (
    audit_leaf_object,
    log_origin,
    ordered_events,
)
from app.services.signing import get_or_create_user_key

router = APIRouter(tags=["assurance"])

# Pilot policy. One finance actor may request and decide a reversal. Set to
# True when a customer requires two-person control.
REVERSAL_REQUIRES_DUAL_CONTROL = False


class CreateRunIn(Scoped):
    invoice_id: Text
    idempotency_key: Text | None = None


class ApprovalIn(StrictModel):
    run_id: Text
    invoice_line_id: Text
    decision: Literal["approved", "rejected"]
    amount: Decimal = Field(
        ge=0,
        le=Decimal(100000000),
        max_digits=18,
        decimal_places=2,
        allow_inf_nan=False,
    )
    reason: str = Field(min_length=3, max_length=2000)
    run_version: int = Field(ge=1)
    client_signature: str | None = None
    client_public_key_spki: str | None = None


class ExportIn(Scoped):
    run_id: Text
    idempotency_key: Text | None = None


class ReversalIn(StrictModel):
    approval_id: Text
    amount: Decimal = Field(
        gt=0,
        le=Decimal(100000000),
        max_digits=18,
        decimal_places=2,
        allow_inf_nan=False,
    )
    reason: str = Field(min_length=3, max_length=2000)


class ReversalDecisionIn(StrictModel):
    decision: Literal["approved", "rejected"]
    reason: str = Field(min_length=3, max_length=2000)


def _hash(payload):
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode()
    ).hexdigest()


def _trusted(run):
    if not run or not run.created_by or not run.input_snapshot:
        return False
    try:
        return _hash(json.loads(run.input_snapshot)) == run.input_hash
    except (ValueError, TypeError):
        return False


def _contract_input(db, cv):
    return ContractVersionInput(
        id=cv.id,
        status=cv.status,
        effective_from=utc(cv.effective_from),
        effective_to=utc(cv.effective_to),
        currency=cv.currency,
        rate_lines=[
            fields(
                r,
                "work_code",
                "unit",
                "rate",
                "cap_hours",
                "minimum_hours",
                "standby_rate",
                "standby_explicit",
                "minimum_explicit",
            )
            for r in db.query(RateLine)
            .filter_by(contract_version_id=cv.id)
            .order_by(RateLine.id)
        ],
        lifecycle_status=getattr(cv, "lifecycle_status", None),
        tax_treatment=getattr(cv, "tax_treatment", "none") or "none",
        tax_rate_percent=getattr(cv, "tax_rate_percent", Decimal(0)) or Decimal(0),
    )


def _suspected_duplicate(db, invoice, line):
    """Scope a duplicate candidate to one tenant, site and contractor.

    The query stays inside the invoice organisation and site because a
    fingerprint from another tenant or site is not evidence about this
    invoice. The pure engine function then applies the matching rules.
    """
    rows = (
        db.query(InvoiceLine, Invoice)
        .join(Invoice, InvoiceLine.invoice_id == Invoice.id)
        .filter(
            Invoice.org_id == invoice.org_id,
            Invoice.site_id == invoice.site_id,
            Invoice.contractor_id == invoice.contractor_id,
            Invoice.id != invoice.id,
            InvoiceLine.work_code == line.work_code,
        )
        .order_by(Invoice.id, InvoiceLine.id)
        .all()
    )
    priors = [
        InvoiceFingerprint(
            prior_invoice.id,
            prior_invoice.contractor_id,
            prior_invoice.supplier_invoice_no,
            prior_line.work_code,
            prior_line.unit,
            prior_line.quantity,
            prior_line.unit_price,
            prior_line.service_date,
        )
        for prior_line, prior_invoice in rows
    ]
    current = InvoiceFingerprint(
        invoice.id,
        invoice.contractor_id,
        invoice.supplier_invoice_no,
        line.work_code,
        line.unit,
        line.quantity,
        line.unit_price,
        line.service_date,
    )
    return find_suspected_duplicate(current, priors)


def _run_out(db, run):
    results = []
    for row in (
        db.query(ReconciliationLineResult)
        .filter_by(run_id=run.id)
        .order_by(ReconciliationLineResult.invoice_line_id)
    ):
        decision = (
            db.query(Approval)
            .filter_by(run_id=run.id, invoice_line_id=row.invoice_line_id)
            .first()
        )
        results.append(
            {
                **fields(
                    row,
                    "id",
                    "invoice_line_id",
                    "invoiced_amount",
                    "supported_amount",
                    "unverified_amount",
                    "quantified_variance",
                    "explanation",
                    "evidence_refs",
                ),
                "approved_amount": str(decision.amount)
                if decision and decision.decision == "approved"
                else "0.00",
                "decision": decision.decision if decision else None,
                "findings": [
                    fields(
                        f,
                        "id",
                        "rule_code",
                        "severity",
                        "status",
                        "message",
                        "quantified_amount",
                    )
                    for f in db.query(Finding)
                    .filter_by(run_id=run.id, invoice_line_id=row.invoice_line_id)
                    .order_by(Finding.rule_code)
                ],
            }
        )
    output = {
        **fields(
            run,
            "id",
            "invoice_id",
            "is_current",
            "status",
            "version",
            "created_by",
            "input_hash",
            "rule_set_version",
            "completed_at",
        ),
        "results": results,
        "input_snapshot": json.loads(run.input_snapshot) if _trusted(run) else None,
        "legacy_quarantined": not _trusted(run),
    }
    if not _trusted(run):
        output.update(status="legacy_quarantined", is_current=False)
        for row in output["results"]:
            row["approved_amount"] = "0.00"
    return output


@router.post("/reconciliation/runs")
def create_run(
    body: CreateRunIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    return reconcile_invoice(body, user, db)


def reconcile_invoice(body, user, db, *, commit=True):
    scope(db, user, body.org_id, body.site_id, "ap_analyst")
    invoice = db.query(Invoice).filter_by(id=body.invoice_id).with_for_update().first()
    if not invoice or (invoice.org_id, invoice.site_id) != (body.org_id, body.site_id):
        raise HTTPException(404, "Invoice not found")
    if body.idempotency_key:
        existing = (
            db.query(ReconciliationRun)
            .filter_by(invoice_id=invoice.id, idempotency_key=body.idempotency_key)
            .first()
        )
        if existing:
            return _run_out(db, existing)
    prior = (
        db.query(ReconciliationRun)
        .filter_by(invoice_id=invoice.id, is_current=True)
        .all()
    )
    for old in prior:
        if db.query(Approval).filter_by(run_id=old.id).first():
            raise HTTPException(
                409,
                "A decided invoice cannot be rerun; explicit audited reversal is required",
            )
        old.is_current = False
        for allocation in db.query(EvidenceAllocation).filter_by(
            reconciliation_run_id=old.id, status="reserved"
        ):
            allocation.status, allocation.released_at = "released", datetime.now(UTC)
        audit(db, user, old, "run.superseded")
    db.flush()
    versions = [
        _contract_input(db, cv)
        for cv in db.query(ContractVersion)
        .filter_by(contract_id=invoice.contract_id)
        .all()
    ]
    run = ReconciliationRun(
        org_id=invoice.org_id,
        site_id=invoice.site_id,
        invoice_id=invoice.id,
        created_by=user.id,
        idempotency_key=body.idempotency_key,
        status="running",
        version=1,
        rule_set_version="pilot-1.2",
    )
    db.add(run)
    db.flush()
    lines = (
        db.query(InvoiceLine)
        .filter_by(invoice_id=invoice.id)
        .order_by(InvoiceLine.line_no)
        .all()
    )
    if not lines:
        raise HTTPException(409, "Invoice has no lines")
    snapshots = []
    for line in lines:
        cv = (
            select_contract_version(versions, utc(line.service_date))
            if line.service_date
            else None
        )
        matching = []
        if line.work_reference and line.service_date is not None:
            matching = (
                db.query(WorkRecord)
                .filter_by(
                    org_id=invoice.org_id,
                    site_id=invoice.site_id,
                    contract_id=invoice.contract_id,
                    work_reference=line.work_reference,
                    work_code=line.work_code,
                    unit=line.unit,
                    status="attested",
                )
                .order_by(WorkRecord.id)
                .with_for_update()
                .all()
            )
            matching = [
                w
                for w in matching
                if utc(w.service_date).date() == utc(line.service_date).date()
            ]
        qty, conflict, ambiguous = Decimal(0), False, len(matching) > 1
        refs = []
        evidence_expired = False
        if len(matching) == 1:
            work = matching[0]
            if work.evidence_expires_at is not None and utc(
                work.evidence_expires_at
            ) < utc(line.service_date):
                evidence_expired = True
            else:
                used = allocated_quantity(db, work.id)
                remaining = work.quantity - used
                if remaining <= 0 or (used > 0 and line.quantity > remaining):
                    conflict = True
                else:
                    qty = min(line.quantity, remaining)
                    reserve_allocation(db, work.id, line.id, run.id, qty)
                    refs = [work.id]
        duplicate_line = bool(
            line.work_reference
            and sum(1 for other in lines if other.work_reference == line.work_reference)
            > 1
        )
        suspected_duplicate = _suspected_duplicate(db, invoice, line)
        out_of_contract = cv is None and any(v.status == "approved" for v in versions)
        result = reconcile_line(
            InvoiceLineInput(
                line.id,
                line.quantity,
                line.unit,
                line.unit_price,
                utc(line.service_date),
                line.work_code,
                line.work_reference,
            ),
            cv
            if cv is not None
            and invoice.currency == cv.currency
            and is_supported(cv.currency)
            else None,
            qty,
            refs,
            duplicate_invoice=False,
            duplicate_work_ref=conflict or duplicate_line,
            service_out_of_contract=out_of_contract,
            suspected_duplicate=suspected_duplicate,
            evidence_expired=evidence_expired,
        )
        if ambiguous:
            result.findings.append(
                {
                    "rule_code": "R005",
                    "severity": "high",
                    "message": "Multiple attested records match; evidence is ambiguous and amount remains unverified.",
                }
            )
        if conflict:
            result.findings.append(
                {
                    "rule_code": "R005",
                    "severity": "high",
                    "message": "Evidence allocation conflict: verified quantity is reserved or consumed by another invoice.",
                }
            )
        if result.supported_amount <= 0:
            for allocation in db.query(EvidenceAllocation).filter_by(
                reconciliation_run_id=run.id, invoice_line_id=line.id
            ):
                allocation.status, allocation.released_at = (
                    "released",
                    datetime.now(UTC),
                )
        db.add(
            ReconciliationLineResult(
                run_id=run.id,
                invoice_line_id=line.id,
                invoiced_amount=result.invoiced_amount,
                supported_amount=result.supported_amount,
                unverified_amount=result.unverified_amount,
                quantified_variance=result.quantified_variance,
                approved_amount=0,
                explanation=result.explanation,
                evidence_refs=",".join(refs),
                evidence_status=result.evidence_status,
            )
        )
        for detail in result.findings:
            finding = Finding(run_id=run.id, invoice_line_id=line.id, **detail)
            db.add(finding)
            db.flush()
            db.add(
                Case(
                    org_id=invoice.org_id,
                    site_id=invoice.site_id,
                    finding_id=finding.id,
                )
            )
        snapshots.append(
            {
                "invoice_line": fields(
                    line,
                    "id",
                    "quantity",
                    "unit",
                    "unit_price",
                    "service_date",
                    "work_code",
                    "work_reference",
                ),
                "contract": {
                    "id": cv.id,
                    "effective_from": str(cv.effective_from),
                    "effective_to": str(cv.effective_to),
                    "currency": cv.currency,
                    "lifecycle_status": cv.lifecycle_status,
                    "tax_treatment": cv.tax_treatment,
                    "tax_rate_percent": str(cv.tax_rate_percent),
                    "rates": cv.rate_lines,
                }
                if cv
                else None,
                "evidence": [
                    fields(
                        w,
                        "id",
                        "quantity",
                        "status",
                        "attested_by",
                        "attested_at",
                        "service_date",
                        "work_reference",
                        "work_package_id",
                        "location_ref",
                        "equipment_ref",
                        "operator_ref",
                        "source_type",
                        "evidence_category",
                        "source_system",
                        "source_record_id",
                    )
                    for w in matching
                ],
                "allocated_quantity": str(qty),
                "evidence_status": result.evidence_status,
                "allocation_conflict": conflict,
                "duplicate_line": duplicate_line,
                "suspected_duplicate_invoice_id": (
                    suspected_duplicate.invoice_id if suspected_duplicate else None
                ),
                "suspected_duplicate_basis": (
                    suspected_duplicate.basis if suspected_duplicate else None
                ),
            }
        )
    snapshot = {
        "rule_set_version": run.rule_set_version,
        "invoice_id": invoice.id,
        "currency": invoice.currency,
        "lines": snapshots,
    }
    run.input_snapshot = json.dumps(snapshot, sort_keys=True, default=str)
    run.input_hash, run.status, run.completed_at = (
        _hash(snapshot),
        "completed",
        datetime.now(UTC),
    )
    invoice.status = "reconciled"
    audit(
        db,
        user,
        run,
        "run.completed",
        {"input_hash": run.input_hash, "lines": len(lines)},
    )
    if commit:
        db.commit()
    else:
        db.flush()
    return _run_out(db, run)


@router.get("/reconciliation/runs/{run_id}")
def get_run(run_id: str, user=Depends(get_current_user), db: Session = Depends(get_db)):
    return _run_out(db, entity_scope(db, user, db.get(ReconciliationRun, run_id)))


@router.post("/approvals")
def create_approval(
    body: ApprovalIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    run = entity_scope(
        db,
        user,
        db.query(ReconciliationRun).filter_by(id=body.run_id).with_for_update().first(),
        "finance_approver",
    )
    invoice = db.get(Invoice, run.invoice_id)
    if not _trusted(run) or not invoice.created_by:
        raise HTTPException(
            409,
            "Legacy or incomplete provenance is quarantined; a new controlled invoice is required",
        )
    if db.query(ExportBatch).filter_by(run_id=run.id).first():
        raise HTTPException(
            409,
            "Export finalized this run; further decisions require an audited reversal",
        )
    if (
        not run.is_current
        or run.status != "completed"
        or run.version != body.run_version
    ):
        raise HTTPException(409, "Stale run or review version; refresh before deciding")
    if (
        user.id in (run.created_by, invoice.created_by)
        or db.query(AuditEvent)
        .filter_by(entity_id=invoice.id, actor_id=user.id, action="invoice.updated")
        .first()
    ):
        raise HTTPException(
            403, "Separation of duties: preparer cannot approve their own invoice/run"
        )
    result = (
        db.query(ReconciliationLineResult)
        .filter_by(run_id=run.id, invoice_line_id=body.invoice_line_id)
        .first()
    )
    if not result:
        raise HTTPException(404, "Line result not found")
    if (
        db.query(Approval)
        .filter_by(run_id=run.id, invoice_line_id=body.invoice_line_id)
        .first()
    ):
        raise HTTPException(409, "Line already has an immutable decision")
    if body.decision == "approved":
        if (
            body.amount <= 0
            or body.amount > result.supported_amount
            or result.unverified_amount > 0
        ):
            raise HTTPException(
                422, "Only positive, determined supported amounts may be approved"
            )
        if body.amount > Decimal(50000):
            raise HTTPException(403, "Pilot finance authority is USD 50,000 per line")
    elif body.amount != 0:
        raise HTTPException(422, "Rejected decisions must have amount zero")
    approval_payload = {
        "run_id": run.id,
        "invoice_line_id": body.invoice_line_id,
        "approver_id": user.id,
        "decision": body.decision,
        "amount": str(body.amount),
        "reason": body.reason,
        "version": run.version,
    }
    payload_hash = attestation_hash(approval_payload)
    full_hash = attestation_hash(
        {**approval_payload, "created_at": datetime.now(UTC).isoformat()}
    )
    client_sig = None
    signer_key_id = None
    if body.client_signature and body.client_public_key_spki:
        from app.crypto_sign import verify_webcrypto_signature

        client_msg = canonical_payload(
            {
                "run_id": run.id,
                "invoice_line_id": body.invoice_line_id,
                "decision": body.decision,
                "amount": str(body.amount),
                "reason": body.reason,
                "run_version": run.version,
            }
        )
        if not verify_webcrypto_signature(
            body.client_public_key_spki, client_msg, body.client_signature
        ):
            raise HTTPException(403, "Invalid client signature")
        client_sig = body.client_signature
        # register the public key if not already
        from app.models import UserPublicKey

        if (
            not db.query(UserPublicKey)
            .filter_by(user_id=user.id, spki_b64=body.client_public_key_spki)
            .first()
        ):
            db.add(UserPublicKey(user_id=user.id, spki_b64=body.client_public_key_spki))
            db.flush()
    else:
        signer_key = get_or_create_user_key(db, user.id)
        client_sig = sign_payload(signer_key.encrypted_private_key, payload_hash)
        signer_key_id = signer_key.id
    approval = Approval(
        run_id=run.id,
        invoice_line_id=body.invoice_line_id,
        approver_id=user.id,
        decision=body.decision,
        amount=body.amount,
        reason=body.reason,
        version=run.version,
        attestation_hash=full_hash,
        signature=client_sig,
        signer_key_id=signer_key_id,
    )
    db.add(approval)
    run.version += 1
    for allocation in db.query(EvidenceAllocation).filter_by(
        reconciliation_run_id=run.id,
        invoice_line_id=body.invoice_line_id,
        status="reserved",
    ):
        allocation.status = "consumed" if body.decision == "approved" else "released"
        if allocation.status == "released":
            allocation.released_at = datetime.now(UTC)
    invoice.status = "partially_approved" if body.decision == "approved" else "reviewed"
    db.flush()
    grants = authorization_grants(user, run.org_id, run.site_id, "finance_approver")
    relied_on = grants[0] if grants else None
    audit(
        db,
        user,
        run,
        "line." + body.decision,
        {
            "approval_id": approval.id,
            "line_id": body.invoice_line_id,
            "amount": str(body.amount),
            "reason": body.reason,
            "version": body.run_version,
            # Record the authorization context now, at decision time.
            # Membership can change later, so a reconstruction would not
            # describe what was checked when the decision was made.
            "authorization": {
                "actor_role": "finance_approver",
                "relied_on": {
                    "role": relied_on["role"],
                    "site_id": relied_on["site_id"],
                    "grant_id": relied_on["grant_id"],
                    "scope": "site" if relied_on["site_id"] else "organisation",
                }
                if relied_on
                else None,
                "matching_grants": grants,
                "effective_roles": effective_roles(user, run.org_id, run.site_id),
                "org_id": run.org_id,
                "site_id": run.site_id,
            },
        },
    )
    db.commit()
    return {
        "id": approval.id,
        "decision": approval.decision,
        "amount": str(approval.amount),
        "run_version": run.version,
    }


@router.get("/approvals")
def approvals(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    rows = (
        db.query(Approval)
        .join(ReconciliationRun, Approval.run_id == ReconciliationRun.id)
        .filter(
            ReconciliationRun.org_id == org_id, ReconciliationRun.site_id == site_id
        )
        .order_by(Approval.created_at.desc())
        .limit(200)
    )
    return [
        fields(
            a,
            "id",
            "run_id",
            "invoice_line_id",
            "approver_id",
            "decision",
            "amount",
            "reason",
            "created_at",
        )
        for a in rows
    ]


@router.get("/approvals/{approval_id}/proof-bundle")
def approval_proof_bundle(
    approval_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Emit a portable, signed proof bundle for one recorded decision.

    The frozen run snapshot supplies the contract version and the attested
    evidence, not current rows, so a later contract revision cannot change
    what the bundle says was used. The decision audit event is the Merkle
    leaf, and the checkpoint is signed with the same key that signed the
    approval.
    """
    approval = db.get(Approval, approval_id)
    if approval is None:
        raise HTTPException(404, "Approval not found")
    run = db.get(ReconciliationRun, approval.run_id)
    if run is None:
        raise HTTPException(404, "Approval run not found")
    scope(db, user, run.org_id, run.site_id)
    if not _trusted(run):
        raise HTTPException(409, "Legacy or incomplete provenance is quarantined")
    if not approval.signer_key_id:
        raise HTTPException(409, "Approval has no signing key")
    signer = db.get(UserSigningKey, approval.signer_key_id)
    if signer is None or signer.revoked_at is not None:
        raise HTTPException(409, "Approval signing key is missing or revoked")

    snapshot = json.loads(run.input_snapshot)
    line_snapshot = next(
        (
            entry
            for entry in snapshot.get("lines", [])
            if entry["invoice_line"]["id"] == approval.invoice_line_id
        ),
        None,
    )
    if line_snapshot is None:
        raise HTTPException(409, "Line is not in the frozen run snapshot")
    result = (
        db.query(ReconciliationLineResult)
        .filter_by(run_id=run.id, invoice_line_id=approval.invoice_line_id)
        .first()
    )
    invoice = db.get(Invoice, run.invoice_id)
    line = db.get(InvoiceLine, approval.invoice_line_id)
    if result is None or invoice is None or line is None:
        raise HTTPException(409, "Approval is not linked to a complete result")

    contract = line_snapshot.get("contract") or {}
    rate_line = next(
        (
            rate
            for rate in contract.get("rates", [])
            if rate.get("work_code") == line.work_code and rate.get("unit") == line.unit
        ),
        None,
    )
    findings = [
        fields(finding, "rule_code", "severity", "message", "quantified_amount")
        for finding in db.query(Finding)
        .filter_by(run_id=run.id, invoice_line_id=line.id)
        .order_by(Finding.id)
        .all()
    ]
    origin = log_origin(run.org_id, run.site_id)
    approved_amount = approval.amount if approval.decision == "approved" else Decimal(0)
    payload = {
        "assurance": {
            "product": "MineAssure",
            "origin": origin,
            "generated_at": iso_timestamp(datetime.now(UTC)),
        },
        "invoice": {
            "invoice_id": invoice.id,
            "supplier_invoice_no": invoice.supplier_invoice_no,
            "contractor_id": invoice.contractor_id,
            "currency": invoice.currency,
            "line": {
                "invoice_line_id": line.id,
                "work_code": line.work_code,
                "work_reference": line.work_reference,
                "service_date": fields(line, "service_date")["service_date"],
                "quantity": str(line.quantity),
                "unit": line.unit,
                "unit_price": str(line.unit_price),
            },
        },
        "contract": {
            "contract_id": invoice.contract_id,
            "contract_version_id": contract.get("id"),
            "status": "approved",
            "currency": contract.get("currency"),
            "effective_from": contract.get("effective_from"),
            "effective_to": contract.get("effective_to"),
            "rate_line": {
                "work_code": rate_line.get("work_code"),
                "unit": rate_line.get("unit"),
                "rate": str(rate_line.get("rate")),
                "cap_hours": (
                    str(rate_line.get("cap_hours"))
                    if rate_line.get("cap_hours") is not None
                    else None
                ),
            }
            if rate_line
            else None,
        },
        "evidence": {
            "verified_quantity": line_snapshot.get("allocated_quantity"),
            "work_records": line_snapshot.get("evidence", []),
        },
        "calculation": {
            "invoiced_amount": str(result.invoiced_amount),
            "supported_amount": str(result.supported_amount),
            "unverified_amount": str(result.unverified_amount),
            "quantified_variance": str(result.quantified_variance),
            "approved_amount": str(approved_amount),
            "findings": findings,
            "rule_set_version": run.rule_set_version,
        },
        "decision": {
            "approval_id": approval.id,
            "decision": approval.decision,
            "amount": str(approval.amount),
            "reason": approval.reason,
            "approver_id": approval.approver_id,
            "run_id": run.id,
            "run_version": approval.version,
            "decided_at": (
                iso_timestamp(approval.created_at) if approval.created_at else None
            ),
            "attestation_hash": approval.attestation_hash,
        },
    }

    events = ordered_events(db, run.org_id, run.site_id)
    decision_index = None
    decision_event = None
    decision_detail: dict = {}
    for index, event in enumerate(events):
        if event.action != "line." + approval.decision or event.entity_id != run.id:
            continue
        try:
            detail = json.loads(event.new_value or "{}")
        except ValueError:
            continue
        if detail.get("approval_id") == approval.id:
            decision_index = index
            decision_event = event
            decision_detail = detail
            break
    if decision_index is None:
        raise HTTPException(409, "Decision audit event not found for this approval")

    # The authorization context is copied from the signed audit event that
    # recorded the decision. Older approvals have none, and then the bundle
    # says so instead of reconstructing a role from current membership.
    authorization = decision_detail.get("authorization") or {}
    payload["decision"]["authorization"] = {
        "included": bool(authorization),
        "actor_role": authorization.get("actor_role"),
        "relied_on": authorization.get("relied_on"),
        "matching_grants": authorization.get("matching_grants", []),
        "effective_roles": authorization.get("effective_roles", []),
        "org_id": authorization.get("org_id"),
        "site_id": authorization.get("site_id"),
        "source_event_id": decision_event.id,
    }

    built = build_proof_bundle(
        payload=payload,
        audit_entries=[audit_leaf_object(event) for event in events],
        decision_index=decision_index,
        private_key=load_private_key(signer.encrypted_private_key),
        origin=origin,
    )
    return built.bundle


def _reversal_out(reversal):
    return fields(
        reversal,
        "id",
        "approval_id",
        "amount",
        "currency",
        "status",
        "reason",
        "requested_by",
        "requested_at",
        "decided_by",
        "decided_at",
        "decision_reason",
    )


def _approval_chain(db, approval):
    run = db.get(ReconciliationRun, approval.run_id)
    line = db.get(InvoiceLine, approval.invoice_line_id)
    invoice = db.get(Invoice, line.invoice_id) if line else None
    return run, line, invoice


def _assert_independent_reversal_actor(db, user, approval, line, invoice):
    if user.id == approval.approver_id:
        raise HTTPException(
            403, "The original approver cannot reverse their own approval"
        )
    if invoice is not None and invoice.created_by and user.id == invoice.created_by:
        raise HTTPException(403, "The invoice preparer cannot reverse an approval")
    attested = (
        db.query(WorkRecord)
        .join(EvidenceAllocation, EvidenceAllocation.work_record_id == WorkRecord.id)
        .filter(
            EvidenceAllocation.reconciliation_run_id == approval.run_id,
            EvidenceAllocation.invoice_line_id == line.id,
            WorkRecord.attested_by == user.id,
        )
        .first()
    )
    if attested:
        raise HTTPException(403, "The evidence attester cannot reverse an approval")


def _recompute_invoice_status(db, invoice):
    if invoice is None:
        return
    approvals = (
        db.query(Approval)
        .join(ReconciliationRun, Approval.run_id == ReconciliationRun.id)
        .filter(
            ReconciliationRun.invoice_id == invoice.id,
            Approval.decision == "approved",
        )
        .all()
    )
    net = sum((approval.amount for approval in approvals), Decimal(0))
    for approval in approvals:
        for reversal in db.query(Reversal).filter_by(
            approval_id=approval.id, status="approved"
        ):
            net -= reversal.amount
    invoice.status = "reversed" if net <= 0 else "partially_approved"


def _compensating_export(db, user, reversal, approval, run, line, invoice):
    original = db.query(ExportLine).filter_by(approval_id=approval.id).first()
    if original is None:
        return None
    batch = ExportBatch(
        org_id=reversal.org_id,
        site_id=reversal.site_id,
        status="reversal",
        run_id=None,
        created_by=user.id,
        idempotency_key=f"reversal-{reversal.id}",
        attestation_hash=attestation_hash(
            {
                "reversal_id": reversal.id,
                "approval_id": approval.id,
                "amount": str(reversal.amount),
            }
        ),
    )
    db.add(batch)
    db.flush()
    minor = -to_minor(reversal.amount, reversal.currency)
    db.add(
        ExportLine(
            export_batch_id=batch.id,
            invoice_line_id=line.id,
            approval_id=approval.id,
            amount_minor=minor,
            currency=reversal.currency,
            provenance=f"reversal={reversal.id};approval={approval.id}",
        )
    )
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        [
            "batch_id",
            "organisation",
            "site",
            "contractor",
            "invoice",
            "line",
            "work_code",
            "service_date",
            "currency",
            "amount_minor",
            "run_id",
            "approval_id",
            "input_hash",
        ]
    )
    writer.writerow(
        [
            csv_safe(value)
            for value in [
                batch.id,
                run.org_id,
                run.site_id,
                invoice.contractor_id,
                invoice.supplier_invoice_no,
                line.line_no,
                line.work_code,
                line.service_date.date().isoformat() if line.service_date else "",
                reversal.currency,
                minor,
                run.id,
                approval.id,
                run.input_hash,
            ]
        ]
    )
    batch.artifact_text = stream.getvalue()
    batch.artifact_hash = hashlib.sha256(batch.artifact_text.encode()).hexdigest()
    return batch


@router.post("/reversals")
def request_reversal(
    body: ReversalIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    approval = (
        db.query(Approval).filter_by(id=body.approval_id).with_for_update().first()
    )
    if approval is None:
        raise HTTPException(404, "Approval not found")
    run, line, invoice = _approval_chain(db, approval)
    if run is None or line is None or invoice is None:
        raise HTTPException(409, "Approval is not linked to a complete run and invoice")
    scope(db, user, run.org_id, run.site_id, "finance_approver")
    if approval.decision != "approved":
        raise HTTPException(409, "Only an approved decision can be reversed")
    _assert_independent_reversal_actor(db, user, approval, line, invoice)
    if body.amount > approval.amount:
        raise HTTPException(422, "Reversal cannot exceed the approved amount")
    active = (
        db.query(Reversal)
        .filter(
            Reversal.approval_id == approval.id,
            Reversal.status.in_(("requested", "approved")),
        )
        .first()
    )
    if active is not None:
        raise HTTPException(409, "An active reversal already exists for this approval")
    payload_hash = attestation_hash(
        {
            "approval_id": approval.id,
            "amount": str(body.amount),
            "reason": body.reason,
            "requested_by": user.id,
        }
    )
    signer = get_or_create_user_key(db, user.id)
    invoice_currency = db.get(Invoice, run.invoice_id).currency
    reversal = Reversal(
        org_id=run.org_id,
        site_id=run.site_id,
        approval_id=approval.id,
        amount=body.amount,
        currency=invoice_currency,
        reason=body.reason,
        status="requested",
        requested_by=user.id,
        attestation_hash=payload_hash,
        signature=sign_payload(signer.encrypted_private_key, payload_hash),
        signer_key_id=signer.id,
    )
    db.add(reversal)
    db.flush()
    audit(
        db,
        user,
        reversal,
        "reversal.requested",
        {
            "approval_id": approval.id,
            "amount": str(body.amount),
            "reason": body.reason,
            "hash": payload_hash,
        },
    )
    db.commit()
    return _reversal_out(reversal)


@router.get("/reversals")
def reversals(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id, "finance_approver", "auditor", "tenant_admin")
    rows = (
        db.query(Reversal)
        .filter_by(org_id=org_id, site_id=site_id)
        .order_by(Reversal.requested_at.desc())
        .limit(200)
    )
    return [_reversal_out(row) for row in rows]


@router.post("/reversals/{reversal_id}/decide")
def decide_reversal(
    reversal_id: str,
    body: ReversalDecisionIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    reversal = db.query(Reversal).filter_by(id=reversal_id).with_for_update().first()
    if reversal is None:
        raise HTTPException(404, "Reversal not found")
    scope(db, user, reversal.org_id, reversal.site_id, "finance_approver")
    if reversal.status != "requested":
        raise HTTPException(409, "Reversal has already been decided")
    if REVERSAL_REQUIRES_DUAL_CONTROL and user.id == reversal.requested_by:
        raise HTTPException(
            403, "Dual control, the requester cannot decide the reversal"
        )
    approval = (
        db.query(Approval).filter_by(id=reversal.approval_id).with_for_update().first()
    )
    if approval is None:
        raise HTTPException(409, "Original approval is missing")
    run, line, invoice = _approval_chain(db, approval)
    if run is None or line is None or invoice is None:
        raise HTTPException(
            409, "Original approval is not linked to a complete run and invoice"
        )
    _assert_independent_reversal_actor(db, user, approval, line, invoice)
    if body.decision == "approved" and reversal.amount > approval.amount:
        raise HTTPException(422, "Reversal cannot exceed the approved amount")
    reversal.status = body.decision
    reversal.decided_by = user.id
    reversal.decided_at = datetime.now(UTC)
    reversal.decision_reason = body.reason
    decision_hash = attestation_hash(
        {
            "reversal_id": reversal.id,
            "decision": body.decision,
            "amount": str(reversal.amount),
            "reason": body.reason,
            "decided_by": user.id,
        }
    )
    signer = get_or_create_user_key(db, user.id)
    reversal.signature = sign_payload(signer.encrypted_private_key, decision_hash)
    reversal.signer_key_id = signer.id
    reversal.attestation_hash = attestation_hash(
        {"request": reversal.attestation_hash, "decision": decision_hash}
    )
    batch = None
    if body.decision == "approved":
        batch = _compensating_export(db, user, reversal, approval, run, line, invoice)
        _recompute_invoice_status(db, invoice)
    audit(
        db,
        user,
        reversal,
        f"reversal.{body.decision}",
        {
            "approval_id": approval.id,
            "amount": str(reversal.amount),
            "reason": body.reason,
            "hash": decision_hash,
            "compensating_export_id": batch.id if batch else None,
        },
    )
    db.commit()
    return {
        **_reversal_out(reversal),
        "compensating_export_id": batch.id if batch else None,
    }


def _export_out(db, batch):
    lines = (
        db.query(ExportLine)
        .filter_by(export_batch_id=batch.id)
        .order_by(ExportLine.invoice_line_id)
        .all()
    )
    return {
        **fields(batch, "id", "status", "run_id", "artifact_hash", "created_at"),
        "total_minor": sum(line.amount_minor for line in lines),
        "currency": lines[0].currency if lines else None,
        "line_count": len(lines),
        "download_url": f"/api/v1/exports/{batch.id}/download",
    }


def csv_safe(value):
    text = str(value or "")
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


@router.post("/exports")
def create_export(
    body: ExportIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    scope(db, user, body.org_id, body.site_id, "finance_approver")
    run = (
        db.query(ReconciliationRun).filter_by(id=body.run_id).with_for_update().first()
    )
    if not run or (run.org_id, run.site_id) != (body.org_id, body.site_id):
        raise HTTPException(404, "Run not found")
    if not _trusted(run) or not db.get(Invoice, run.invoice_id).created_by:
        raise HTTPException(409, "Legacy or incomplete provenance cannot be exported")
    if not run.is_current:
        raise HTTPException(409, "Cannot export a stale run")
    if body.idempotency_key:
        keyed = (
            db.query(ExportBatch)
            .filter_by(
                org_id=body.org_id,
                site_id=body.site_id,
                idempotency_key=body.idempotency_key,
            )
            .first()
        )
        if keyed:
            if keyed.run_id != run.id:
                raise HTTPException(
                    409, "Idempotency key was already used for a different run"
                )
            return _export_out(db, keyed)
    existing = db.query(ExportBatch).filter_by(run_id=run.id).first()
    if existing:
        return _export_out(db, existing)
    approved = (
        db.query(Approval)
        .filter_by(run_id=run.id, decision="approved")
        .order_by(Approval.invoice_line_id)
        .all()
    )
    if not approved:
        raise HTTPException(409, "No approved costs to export")
    batch = ExportBatch(
        org_id=run.org_id,
        site_id=run.site_id,
        run_id=run.id,
        created_by=user.id,
        idempotency_key=body.idempotency_key,
        status="created",
        attestation_hash=attestation_hash(
            {
                "run_id": run.id,
                "org_id": run.org_id,
                "site_id": run.site_id,
                "created_by": user.id,
                "input_hash": run.input_hash,
                "approved_ids": [a.id for a in approved],
            }
        ),
    )
    db.add(batch)
    db.flush()
    invoice = db.get(Invoice, run.invoice_id)
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        [
            "batch_id",
            "organisation",
            "site",
            "contractor",
            "invoice",
            "line",
            "work_code",
            "service_date",
            "currency",
            "amount_minor",
            "run_id",
            "approval_id",
            "input_hash",
        ]
    )
    for decision in approved:
        line = db.get(InvoiceLine, decision.invoice_line_id)
        currency = invoice.currency
        minor = to_minor(decision.amount, currency)
        db.add(
            ExportLine(
                export_batch_id=batch.id,
                invoice_line_id=line.id,
                approval_id=decision.id,
                amount_minor=minor,
                currency=currency,
                provenance=f"run={run.id};approval={decision.id};input_hash={run.input_hash}",
            )
        )
        writer.writerow(
            [
                csv_safe(v)
                for v in [
                    batch.id,
                    run.org_id,
                    run.site_id,
                    invoice.contractor_id,
                    invoice.supplier_invoice_no,
                    line.line_no,
                    line.work_code,
                    line.service_date.date().isoformat(),
                    currency,
                    minor,
                    run.id,
                    decision.id,
                    run.input_hash,
                ]
            ]
        )
    batch.artifact_text = stream.getvalue()
    batch.artifact_hash = hashlib.sha256(batch.artifact_text.encode()).hexdigest()
    audit(
        db,
        user,
        batch,
        "export.created",
        {"hash": batch.artifact_hash, "approved_lines": len(approved)},
    )
    db.commit()
    return _export_out(db, batch)


@router.get("/exports")
def exports(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id, "finance_approver", "auditor", "tenant_admin")
    return [
        _export_out(db, b)
        for b in db.query(ExportBatch)
        .filter_by(org_id=org_id, site_id=site_id)
        .order_by(ExportBatch.created_at.desc())
        .limit(200)
    ]


@router.get("/exports/{batch_id}/download")
def download(
    batch_id: str, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    batch = entity_scope(
        db,
        user,
        db.get(ExportBatch, batch_id),
        "finance_approver",
        "auditor",
        "tenant_admin",
    )
    if (
        not batch.artifact_text
        or hashlib.sha256(batch.artifact_text.encode()).hexdigest()
        != batch.artifact_hash
    ):
        raise HTTPException(409, "Legacy or invalid export artifact is quarantined")
    return Response(
        batch.artifact_text or "",
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="mineassure-{batch.id}.csv"',
            "X-Artifact-SHA256": batch.artifact_hash or "",
            **digest_fields(batch.artifact_text or ""),
        },
    )


class CreateCaseIn(Scoped):
    finding_id: Text
    assignee_id: Text | None = None


class CommentIn(StrictModel):
    body: str = Field(min_length=1, max_length=4000)


@router.post("/cases")
def create_case(
    body: CreateCaseIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    scope(db, user, body.org_id, body.site_id, "ap_analyst", "finance_approver")
    finding = db.get(Finding, body.finding_id)
    run = db.get(ReconciliationRun, finding.run_id) if finding else None
    if not run or (run.org_id, run.site_id) != (body.org_id, body.site_id):
        raise HTTPException(404, "Finding not found")
    if body.assignee_id:
        raise HTTPException(
            422,
            "Assignment requires a reviewed site membership workflow; leave unassigned",
        )
    case = Case(org_id=body.org_id, site_id=body.site_id, finding_id=finding.id)
    db.add(case)
    db.flush()
    audit(db, user, case, "case.opened")
    db.commit()
    return fields(case, "id", "status", "assignee_id")


@router.get("/cases")
def cases(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    out = []
    for case in (
        db.query(Case)
        .filter_by(org_id=org_id, site_id=site_id)
        .order_by(Case.created_at.desc())
        .limit(200)
    ):
        finding = db.get(Finding, case.finding_id)
        run = db.get(ReconciliationRun, finding.run_id) if finding else None
        if run and not run.is_current:
            continue
        out.append(
            {
                **fields(
                    case, "id", "status", "assignee_id", "finding_id", "created_at"
                ),
                "rule_code": finding.rule_code if finding else None,
                "rule": finding.rule_code if finding else None,
                "message": finding.message if finding else "Investigation",
                "invoice_id": run.invoice_id if run else None,
                "comments": [
                    fields(c, "id", "body", "author_id", "created_at")
                    for c in db.query(CaseComment)
                    .filter_by(case_id=case.id)
                    .order_by(CaseComment.created_at)
                ],
            }
        )
    return out


@router.post("/cases/{case_id}/comments")
def add_comment(
    case_id: str,
    body: CommentIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = entity_scope(
        db, user, db.get(Case, case_id), "ap_analyst", "finance_approver"
    )
    comment = CaseComment(case_id=case.id, author_id=user.id, body=body.body)
    db.add(comment)
    audit(db, user, case, "case.commented", {"body": body.body})
    db.commit()
    return fields(comment, "id", "body", "author_id", "created_at")


@router.get("/audit")
def audit_history(
    org_id: str,
    site_id: str,
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    return [
        fields(
            e,
            "id",
            "actor_id",
            "action",
            "entity_type",
            "entity_id",
            "new_value",
            "request_id",
            "created_at",
        )
        for e in db.query(AuditEvent)
        .filter_by(org_id=org_id, site_id=site_id)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id)
        .offset(offset)
        .limit(limit)
    ]


@router.get("/dashboard")
def dashboard(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    totals = {
        name: Decimal(0)
        for name in (
            "invoiced_amount",
            "supported_amount",
            "unverified_amount",
            "quantified_variance",
            "approved_amount",
        )
    }
    coverage = {
        "line_count": 0,
        "evidenced_lines": 0,
        "determined_lines": 0,
        "approved_lines": 0,
        "disputed_lines": 0,
        "recovered_lines": 0,
    }
    recoveries_total = Decimal(0)
    invoices = db.query(Invoice).filter_by(org_id=org_id, site_id=site_id).all()
    for invoice in invoices:
        invoice_lines = db.query(InvoiceLine).filter_by(invoice_id=invoice.id).all()
        totals["invoiced_amount"] += sum(
            (line.amount for line in invoice_lines), Decimal(0)
        )
        run = (
            db.query(ReconciliationRun)
            .filter_by(invoice_id=invoice.id, is_current=True)
            .first()
        )
        if _trusted(run):
            run_approved = Decimal(0)
            run_recovered = Decimal(0)
            for result in db.query(ReconciliationLineResult).filter_by(run_id=run.id):
                totals["supported_amount"] += result.supported_amount
                totals["unverified_amount"] += result.unverified_amount
                totals["quantified_variance"] += result.quantified_variance
                coverage["line_count"] += 1
                if bool(result.evidence_refs):
                    coverage["evidenced_lines"] += 1
                if result.unverified_amount == 0:
                    coverage["determined_lines"] += 1
                line_approved = sum(
                    (
                        a.amount
                        for a in db.query(Approval).filter_by(
                            run_id=run.id,
                            invoice_line_id=result.invoice_line_id,
                            decision="approved",
                        )
                    ),
                    Decimal(0),
                )
                line_recovered = _run_recovery_total(db, run.id, result.invoice_line_id)
                if line_approved > 0:
                    coverage["approved_lines"] += 1
                    run_approved += line_approved
                run_recovered += line_recovered
                if line_recovered > 0:
                    coverage["recovered_lines"] += 1
            totals["approved_amount"] += run_approved
            recoveries_total += run_recovered
        else:
            totals["unverified_amount"] += sum(
                (line.amount for line in invoice_lines), Decimal(0)
            )
            coverage["line_count"] += len(invoice_lines)

    def _empty_money() -> dict[str, Decimal]:
        return {
            "invoiced_amount": Decimal(0),
            "supported_amount": Decimal(0),
            "unverified_amount": Decimal(0),
            "quantified_variance": Decimal(0),
            "approved_amount": Decimal(0),
            "reversed_amount": Decimal(0),
            "payment_adjustments": Decimal(0),
        }

    totals_by_currency: dict[str, dict[str, Decimal]] = {}
    trends_map: dict[tuple[str, str], dict[str, Decimal]] = {}
    for invoice in invoices:
        currency = invoice.currency or "USD"
        bucket = totals_by_currency.setdefault(currency, _empty_money())
        invoice_lines = db.query(InvoiceLine).filter_by(invoice_id=invoice.id).all()
        invoiced_total = sum((line.amount for line in invoice_lines), Decimal(0))
        bucket["invoiced_amount"] += invoiced_total
        run = (
            db.query(ReconciliationRun)
            .filter_by(invoice_id=invoice.id, is_current=True)
            .first()
        )
        if not _trusted(run):
            bucket["unverified_amount"] += invoiced_total
            continue
        run_approved = Decimal(0)
        run_reversed = Decimal(0)
        for result in db.query(ReconciliationLineResult).filter_by(run_id=run.id):
            bucket["supported_amount"] += result.supported_amount or Decimal(0)
            bucket["unverified_amount"] += result.unverified_amount or Decimal(0)
            bucket["quantified_variance"] += result.quantified_variance or Decimal(0)
            approval = (
                db.query(Approval)
                .filter_by(
                    run_id=run.id,
                    invoice_line_id=result.invoice_line_id,
                    decision="approved",
                )
                .first()
            )
            if approval:
                approved = approval.amount or Decimal(0)
                reversed_amount = _run_recovery_total(
                    db, run.id, result.invoice_line_id
                )
                bucket["approved_amount"] += approved
                bucket["reversed_amount"] += reversed_amount
                bucket["payment_adjustments"] += max(
                    Decimal(0), (result.invoiced_amount or Decimal(0)) - approved
                )
                run_approved += approved
                run_reversed += reversed_amount
        if run.completed_at is not None:
            trend = trends_map.setdefault(
                (_month_label(run.completed_at), currency),
                {
                    "invoiced_amount": Decimal(0),
                    "supported_amount": Decimal(0),
                    "approved_amount": Decimal(0),
                    "reversed_amount": Decimal(0),
                },
            )
            for result in db.query(ReconciliationLineResult).filter_by(run_id=run.id):
                trend["invoiced_amount"] += result.invoiced_amount or Decimal(0)
                trend["supported_amount"] += result.supported_amount or Decimal(0)
            trend["approved_amount"] += run_approved
            trend["reversed_amount"] += run_reversed

    def _money(value: Decimal, currency: str) -> str:
        return str(value.quantize(amount_quantum(currency)))

    trends = [
        {
            "month": month,
            "currency": currency,
            **{key: _money(value, currency) for key, value in values.items()},
        }
        for (month, currency), values in sorted(trends_map.items())
    ]
    if trends:
        keep_months = sorted({row["month"] for row in trends})[-6:]
        trends = [row for row in trends if row["month"] in keep_months]
    payment_adjustments_total = sum(
        (bucket["payment_adjustments"] for bucket in totals_by_currency.values()),
        Decimal(0),
    )
    # Dispute coverage drawn from the dispute register in scope.
    coverage["disputed_lines"] = (
        db.query(Dispute.invoice_line_id)
        .filter(
            Dispute.org_id == org_id,
            Dispute.site_id == site_id,
            Dispute.status.in_(
                ("open", "evidence_requested", "under_review", "escalated")
            ),
        )
        .distinct()
        .count()
    )
    open_disputes = (
        db.query(Dispute)
        .filter(
            Dispute.org_id == org_id,
            Dispute.site_id == site_id,
            Dispute.status.in_(
                ("open", "evidence_requested", "under_review", "escalated")
            ),
        )
        .count()
    )
    return {
        "totals": {k: str(v.quantize(Decimal("0.01"))) for k, v in totals.items()},
        "coverage": {
            **coverage,
            "evidence_coverage_percent": _coverage_percent(
                coverage["evidenced_lines"], coverage["line_count"]
            ),
            "determination_coverage_percent": _coverage_percent(
                coverage["determined_lines"], coverage["line_count"]
            ),
            "approval_coverage_percent": _coverage_percent(
                coverage["approved_lines"], coverage["line_count"]
            ),
        },
        "totals_by_currency": {
            currency: {key: _money(value, currency) for key, value in bucket.items()}
            for currency, bucket in sorted(totals_by_currency.items())
        },
        "measures": {
            "potential_discrepancy_value": str(
                totals["quantified_variance"].quantize(Decimal("0.01"))
            ),
            "confirmed_incorrect_charges": None,
            "payment_adjustments": str(
                payment_adjustments_total.quantize(Decimal("0.01"))
            ),
            "credits_or_recoveries": None,
            "reversed_amount": str(recoveries_total.quantize(Decimal("0.01"))),
            "notes": {
                "confirmed_incorrect_charges": (
                    "Not modelled as a separate authorised investigation outcome. "
                    "Quantified variance remains potential discrepancy only."
                ),
                "payment_adjustments": (
                    "Invoiced minus approved for lines with an approved finance "
                    "decision, summed without combining later reversals."
                ),
                "credits_or_recoveries": (
                    "No payment or credit receipt is modelled. Approved "
                    "reversals are approval corrections reported separately."
                ),
            },
        },
        "measures_by_currency": {
            currency: {
                "potential_discrepancy_value": _money(
                    bucket["quantified_variance"], currency
                ),
                "confirmed_incorrect_charges": None,
                "payment_adjustments": _money(bucket["payment_adjustments"], currency),
                "credits_or_recoveries": None,
                "reversed_amount": _money(bucket["reversed_amount"], currency),
            }
            for currency, bucket in sorted(totals_by_currency.items())
        },
        "trends": trends,
        "invoice_count": len(invoices),
        "invoices": [invoice_row(db, i) for i in invoices[:8]],
        "recent_audit": audit_history(org_id, site_id, 8, 0, user, db),
        "open_disputes": open_disputes,
        "open_cases": db.query(Case)
        .filter_by(org_id=org_id, site_id=site_id, status="open")
        .count(),
    }


def _run_recovery_total(db: Session, run_id: str, invoice_line_id: str) -> Decimal:
    total = Decimal(0)
    for approval in db.query(Approval).filter_by(
        run_id=run_id, invoice_line_id=invoice_line_id, decision="approved"
    ):
        for reversal in db.query(Reversal).filter_by(
            approval_id=approval.id, status="approved"
        ):
            total += reversal.amount
    return total


def _month_label(value) -> str:
    if value is None:
        return "unknown"
    return str(value)[:7]


def _coverage_percent(part: int, whole: int) -> str:
    if whole <= 0:
        return "0.00"
    return str(
        (Decimal(part) / Decimal(whole) * Decimal(100)).quantize(Decimal("0.01"))
    )
