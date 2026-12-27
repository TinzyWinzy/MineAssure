"""PRD v1 change, clarification and statutory reference workflows.

Change requests control contract baselines. Clarifications record questions
and answers without amending anything. Statutory instruments are reference
records with provenance and human applicability review. None of these
workflows determines legal compliance, approves a payment or replaces the
finance approval path in the reconciliation engine.
"""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
)
from pydantic import Field
from sqlalchemy import String as SAString
from sqlalchemy import cast, or_
from sqlalchemy.orm import Session

from app.auth import authorize, get_current_user
from app.currencies import CurrencyError, normalize_currency
from app.db import get_db, set_tenant_context
from app.http_digest import digest_fields
from app.ids import uuid7_str
from app.models import (
    ApprovalPolicy,
    AuditEvent,
    Case,
    ChangeRequest,
    ClarificationRequest,
    Contract,
    Contractor,
    ContractVariation,
    ContractVersion,
    EvidenceFile,
    Finding,
    GovernanceAttachment,
    ImpactReviewTask,
    Invoice,
    InvoiceLine,
    Membership,
    Notification,
    RateLine,
    RegulatoryObligation,
    StatutoryInstrument,
    User,
    WorkRecord,
)
from app.quarantine import DocumentQuarantined, clearance
from app.routers.domain import Scoped, StrictModel, Text
from app.services.access import audit, effective_roles, entity_scope, fields, scope
from app.storage import get_storage

router = APIRouter(tags=["governance"])

LongText = str
Delta = Decimal | None

CHANGE_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"submitted", "withdrawn"},
    "submitted": {"completeness_check", "withdrawn"},
    "completeness_check": {
        "technical_commercial_review",
        "clarification_required",
        "withdrawn",
    },
    "technical_commercial_review": {
        "clarification_required",
        "approval_pending",
        "withdrawn",
    },
    "clarification_required": {"technical_commercial_review", "withdrawn"},
    "approval_pending": {"approved", "rejected", "withdrawn"},
    "approved": {"implemented", "withdrawn"},
    "rejected": set(),
    "withdrawn": set(),
    "implemented": {"verified_closed"},
    "verified_closed": set(),
}

CHANGE_TRANSITION_ROLES: dict[str, tuple[str, ...]] = {
    "submitted": (
        "contract_preparer",
        "operations_verifier",
        "ap_analyst",
        "tenant_admin",
    ),
    "completeness_check": ("contract_preparer", "contract_approver", "tenant_admin"),
    "technical_commercial_review": (
        "contract_preparer",
        "contract_approver",
        "operations_verifier",
        "tenant_admin",
    ),
    "clarification_required": (
        "contract_preparer",
        "contract_approver",
        "operations_verifier",
        "tenant_admin",
    ),
    "approval_pending": ("contract_preparer", "contract_approver", "tenant_admin"),
    "approved": ("contract_approver", "finance_approver", "tenant_admin"),
    "rejected": ("contract_approver", "finance_approver", "tenant_admin"),
    "withdrawn": (
        "contract_preparer",
        "operations_verifier",
        "ap_analyst",
        "contract_approver",
        "finance_approver",
        "tenant_admin",
    ),
    "implemented": ("contract_preparer", "contract_approver", "tenant_admin"),
    "verified_closed": (
        "operations_verifier",
        "finance_approver",
        "contract_approver",
        "tenant_admin",
    ),
}

CLARIFICATION_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"submitted", "withdrawn"},
    "submitted": {"assigned", "withdrawn"},
    "assigned": {"response_received", "escalated", "withdrawn"},
    "response_received": {"under_review", "escalated", "withdrawn"},
    "under_review": {"assigned", "resolved", "escalated", "withdrawn"},
    "escalated": {"assigned", "resolved", "closed", "withdrawn"},
    "resolved": {"closed", "withdrawn"},
    "closed": set(),
    "withdrawn": set(),
}

READ_ROLES_ANY = (
    "tenant_admin",
    "contract_preparer",
    "contract_approver",
    "operations_verifier",
    "ap_analyst",
    "finance_approver",
    "auditor",
)


class ChangeIn(Scoped):
    contract_id: Text
    title: Text
    category: Text = "scope"
    current_state: str = Field(min_length=3, max_length=10000)
    proposed_change: str = Field(min_length=3, max_length=10000)
    reason: str = Field(min_length=3, max_length=10000)
    urgency: Literal["low", "normal", "high", "urgent"] = "normal"
    requested_effective_at: datetime | None = None
    cost_impact_amount: Decimal | None = Field(
        default=None, ge=Decimal(-1000000000), le=Decimal(1000000000)
    )
    cost_currency: str | None = Field(default=None, max_length=3)
    quantity_delta: Decimal | None = Field(
        default=None, ge=Decimal(-1000000), le=Decimal(1000000)
    )
    affected_work_code: Text | None = None
    rate_delta: Decimal | None = Field(
        default=None, ge=Decimal(-1000000), le=Decimal(1000000)
    )
    schedule_impact: str | None = Field(default=None, max_length=4000)
    technical_impact: str | None = Field(default=None, max_length=4000)
    safety_impact: str | None = Field(default=None, max_length=4000)
    environment_impact: str | None = Field(default=None, max_length=4000)
    operational_impact: str | None = Field(default=None, max_length=4000)
    regulatory_impact: str | None = Field(default=None, max_length=4000)
    risk_assessment: str | None = Field(default=None, max_length=4000)
    alternatives: str | None = Field(default=None, max_length=4000)
    implementation_plan: str | None = Field(default=None, max_length=4000)
    rollback_plan: str | None = Field(default=None, max_length=4000)
    supporting_document_refs: str | None = Field(default=None, max_length=4000)


class ChangeTransitionIn(StrictModel):
    status: Literal[
        "submitted",
        "completeness_check",
        "technical_commercial_review",
        "clarification_required",
        "approval_pending",
        "approved",
        "rejected",
        "withdrawn",
        "implemented",
        "verified_closed",
    ]
    expected_revision: int = Field(ge=1)
    note: str | None = Field(default=None, max_length=4000)
    assigned_reviewer_id: str | None = Field(default=None, max_length=200)
    decision_notes: str | None = Field(default=None, max_length=4000)


class ClarificationIn(Scoped):
    subject: Text
    category: Literal[
        "contract_interpretation",
        "scope",
        "rate_or_unit",
        "measurement_method",
        "operational_record",
        "invoice_support",
        "document_conflict",
        "regulatory_reference",
    ] = "contract_interpretation"
    question: str = Field(min_length=3, max_length=10000)
    context: str | None = Field(default=None, max_length=10000)
    clause_reference: str | None = Field(default=None, max_length=2000)
    contract_id: Text | None = None
    invoice_line_id: Text | None = None
    finding_id: Text | None = None
    work_record_id: Text | None = None
    statutory_instrument_id: Text | None = None
    linked_change_request_id: Text | None = None
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    operational_impact: str | None = Field(default=None, max_length=4000)
    financial_impact_amount: Decimal | None = Field(
        default=None, ge=0, le=Decimal(1000000000)
    )
    due_at: datetime | None = None


class ClarificationTransitionIn(StrictModel):
    status: Literal[
        "submitted",
        "assigned",
        "response_received",
        "under_review",
        "resolved",
        "escalated",
        "closed",
        "withdrawn",
    ]
    expected_revision: int = Field(ge=1)
    note: str | None = Field(default=None, max_length=4000)
    assigned_to_id: str | None = Field(default=None, max_length=200)
    response: str | None = Field(default=None, max_length=10000)
    response_document_refs: str | None = Field(default=None, max_length=4000)
    resolution_summary: str | None = Field(default=None, max_length=10000)


class StatutoryInstrumentIn(Scoped):
    title: Text
    si_number: Text
    si_year: int = Field(ge=1900, le=2100)
    issuing_authority: Text
    enabling_act: Text | None = None
    publication_date: datetime | None = None
    effective_date: datetime | None = None
    status: Literal["current", "amended", "repealed", "superseded", "unknown"] = (
        "unknown"
    )
    verification_status: Literal[
        "official_verified", "user_uploaded_unverified", "missing_source"
    ] = "user_uploaded_unverified"
    source_url: str | None = Field(default=None, max_length=1000)
    source_file_ref: Text | None = None
    retrieved_at: datetime | None = None
    language: str = Field(default="en", max_length=20)
    document_version: str = Field(default="1", max_length=50)
    tags: str | None = Field(default=None, max_length=1000)


class StatutoryAmendmentIn(StrictModel):
    title: Text
    si_number: Text
    si_year: int = Field(ge=1900, le=2100)
    issuing_authority: Text | None = None
    enabling_act: Text | None = None
    publication_date: datetime | None = None
    effective_date: datetime | None = None
    status: Literal["current", "amended", "repealed", "superseded", "unknown"] = (
        "unknown"
    )
    verification_status: Literal[
        "official_verified", "user_uploaded_unverified", "missing_source"
    ] = "user_uploaded_unverified"
    source_url: str | None = Field(default=None, max_length=1000)
    source_file_ref: Text | None = None
    retrieved_at: datetime | None = None
    language: str | None = Field(default=None, max_length=20)
    document_version: str = Field(default="2", max_length=50)
    tags: str | None = Field(default=None, max_length=1000)
    relationship_type: Literal[
        "amends", "repeals", "replaces", "consolidates", "supersedes"
    ] = "amends"


class ApplicabilityIn(StrictModel):
    applicability_status: Literal[
        "not_assessed",
        "under_review",
        "considered_applicable",
        "considered_not_applicable",
        "requires_legal_review",
    ]
    rationale: str | None = Field(default=None, max_length=4000)
    expected_revision: int = Field(ge=1)


class VerifySourceIn(StrictModel):
    verification_status: Literal[
        "official_verified", "user_uploaded_unverified", "missing_source"
    ]
    expected_revision: int = Field(ge=1)


class ObligationIn(StrictModel):
    org_id: Text
    site_id: Text | None = None
    statutory_instrument_id: Text
    provision_ref: Text
    summary: str = Field(min_length=3, max_length=10000)
    responsible_owner_id: Text | None = None
    control_owner_id: Text | None = None
    activity: Text | None = None
    contractor_id: Text | None = None
    asset_ref: Text | None = None
    required_evidence: str | None = Field(default=None, max_length=4000)
    review_frequency_days: int | None = Field(default=None, ge=1, le=3650)
    due_at: datetime | None = None


class ObligationUpdateIn(StrictModel):
    expected_revision: int = Field(ge=1)
    status: Literal["open", "under_review", "evidence_attached", "closed", "withdrawn"]
    evidence_status: Literal["not_started", "incomplete", "attached", "reviewed"]
    evidence_refs: str | None = Field(default=None, max_length=4000)
    due_at: datetime | None = None
    responsible_owner_id: Text | None = None
    control_owner_id: Text | None = None
    clear_impact_review: bool = False
    note: str | None = Field(default=None, max_length=4000)


def _active_user(db: Session, user_id: str | None, label: str) -> User | None:
    if user_id is None:
        return None
    found = db.get(User, user_id)
    if found is None or not found.is_active:
        raise HTTPException(422, f"{label} user not found")
    return found


def _si_scope(db: Session, user, org_id: str, site_id: str | None, *roles) -> None:
    if site_id:
        scope(db, user, org_id, site_id, *(roles or READ_ROLES_ANY))
    else:
        authorize(user, org_id, None, *(roles or READ_ROLES_ANY))
        set_tenant_context(db, user_id=user.id, org_id=org_id)


def _contract_checked(
    db: Session, contract_id: str, org_id: str, site_id: str
) -> Contract:
    contract = db.get(Contract, contract_id)
    if contract is None or contract.org_id != org_id or contract.site_id != site_id:
        raise HTTPException(404, "Contract not found")
    return contract


def _check_source_url(url: str | None) -> None:
    if url and not url.startswith(("http://", "https://")):
        raise HTTPException(422, "Source URL must start with http or https")


def _notify(
    db: Session,
    row,
    recipient_id: str | None,
    kind: str,
    title: str,
    dedupe_key: str,
    body: str | None = None,
) -> None:
    if not recipient_id:
        return
    existing = (
        db.query(Notification)
        .filter_by(org_id=row.org_id, dedupe_key=dedupe_key)
        .first()
    )
    if existing is not None:
        return
    db.add(
        Notification(
            org_id=row.org_id,
            site_id=getattr(row, "site_id", None),
            recipient_user_id=recipient_id,
            kind=kind,
            title=title,
            body=body,
            entity_type=row.__tablename__,
            entity_id=row.id,
            link_path="#Governance",
            dedupe_key=dedupe_key,
        )
    )
    db.flush()


def _notify_role_holders(
    db: Session,
    row,
    roles: tuple[str, ...],
    kind: str,
    title: str,
    dedupe_key: str,
    body: str | None = None,
) -> None:
    recipients = (
        db.query(Membership.user_id)
        .filter(
            Membership.org_id == row.org_id,
            Membership.role.in_(roles),
            (Membership.site_id == row.site_id) | (Membership.site_id.is_(None)),
        )
        .distinct()
        .all()
    )
    for (recipient_id,) in recipients:
        if recipient_id != getattr(row, "requester_id", None):
            _notify(
                db, row, recipient_id, kind, title, f"{dedupe_key}:{recipient_id}", body
            )


def _approval_policy(db: Session, org_id: str, site_id: str) -> ApprovalPolicy | None:
    return db.query(ApprovalPolicy).filter_by(org_id=org_id, site_id=site_id).first()


def _create_impact_task(
    db: Session,
    user,
    *,
    new_instrument: StatutoryInstrument,
    superseded_instrument_id: str,
    subject_type: str,
    subject_id: str,
    title: str,
    assignee_user_id: str | None,
    due_at,
    obligation_id: str | None = None,
    contract_id: str | None = None,
    finding_id: str | None = None,
) -> ImpactReviewTask | None:
    dedupe_key = f"impact:{new_instrument.id}:{subject_type}:{subject_id}"
    existing = (
        db.query(ImpactReviewTask)
        .filter_by(org_id=new_instrument.org_id, dedupe_key=dedupe_key)
        .first()
    )
    if existing is not None:
        return existing
    task = ImpactReviewTask(
        org_id=new_instrument.org_id,
        site_id=new_instrument.site_id,
        statutory_instrument_id=new_instrument.id,
        superseded_instrument_id=superseded_instrument_id,
        obligation_id=obligation_id,
        contract_id=contract_id,
        finding_id=finding_id,
        subject_type=subject_type,
        subject_id=subject_id,
        title=title,
        status="open",
        assignee_user_id=assignee_user_id,
        due_at=due_at,
        dedupe_key=dedupe_key,
        created_by=user.id,
    )
    db.add(task)
    db.flush()
    audit(
        db,
        user,
        task,
        "impact_review_task.created",
        {
            "statutory_instrument_id": new_instrument.id,
            "subject_type": subject_type,
            "subject_id": subject_id,
        },
    )
    if assignee_user_id:
        _notify(
            db,
            task,
            assignee_user_id,
            "impact_review_required",
            f"Impact review required: {title}",
            f"impact_task:{task.id}:{assignee_user_id}",
        )
    return task


def _senior_approval_required(db: Session, row: ChangeRequest) -> bool:
    policy = _approval_policy(db, row.org_id, row.site_id)
    if policy is None or not policy.senior_approval_required_above_threshold:
        return False
    if policy.change_threshold_amount is None:
        return False
    cost = abs(row.cost_impact_amount or Decimal(0))
    if cost <= policy.change_threshold_amount:
        return False
    if policy.threshold_currency and row.cost_currency:
        try:
            if normalize_currency(policy.threshold_currency) != normalize_currency(
                row.cost_currency
            ):
                return True
        except CurrencyError:
            return True
    return True


ATTACHMENT_ENTITY_TYPES = {
    "change_requests": (
        ChangeRequest,
        ("contract_preparer", "operations_verifier", "ap_analyst", "tenant_admin"),
    ),
    "clarification_requests": (
        ClarificationRequest,
        (
            "contract_preparer",
            "operations_verifier",
            "ap_analyst",
            "finance_approver",
            "tenant_admin",
        ),
    ),
    "statutory_instruments": (
        StatutoryInstrument,
        ("tenant_admin", "contract_approver"),
    ),
    "regulatory_obligations": (
        RegulatoryObligation,
        ("tenant_admin", "contract_approver", "operations_verifier"),
    ),
}
ATTACHMENT_SUFFIXES = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".txt"}
ATTACHMENT_MAX_BYTES = 5 * 1024 * 1024


def _attachment_entity(db: Session, entity_type: str, entity_id: str):
    spec = ATTACHMENT_ENTITY_TYPES.get(entity_type)
    if spec is None:
        raise HTTPException(422, "Unsupported governance entity type for attachments")
    model, roles = spec
    return db.get(model, entity_id), roles


def _attachment_out(db: Session, row: GovernanceAttachment) -> dict:
    file_row = db.get(EvidenceFile, row.evidence_file_id)
    return {
        **fields(
            row,
            "id",
            "org_id",
            "site_id",
            "entity_type",
            "entity_id",
            "evidence_file_id",
            "category",
            "uploaded_by",
            "created_at",
        ),
        "filename": file_row.filename if file_row else None,
        "mime_type": file_row.mime_type if file_row else None,
        "size_bytes": file_row.size_bytes if file_row else None,
        "sha256": file_row.sha256 if file_row else None,
        "scan_status": file_row.scan_status if file_row else None,
        "scan_engine": file_row.scan_engine if file_row else None,
    }


def _change_out(row: ChangeRequest) -> dict:
    return fields(
        row,
        "id",
        "org_id",
        "site_id",
        "contract_id",
        "title",
        "category",
        "status",
        "current_state",
        "proposed_change",
        "reason",
        "urgency",
        "requested_effective_at",
        "cost_impact_amount",
        "cost_currency",
        "quantity_delta",
        "affected_work_code",
        "rate_delta",
        "schedule_impact",
        "technical_impact",
        "safety_impact",
        "environment_impact",
        "operational_impact",
        "regulatory_impact",
        "risk_assessment",
        "alternatives",
        "implementation_plan",
        "rollback_plan",
        "supporting_document_refs",
        "requester_id",
        "assigned_reviewer_id",
        "decision_by",
        "decision_at",
        "decision_notes",
        "variation_id",
        "resulting_version_id",
        "revision",
        "created_at",
        "updated_at",
    )


def _clarification_out(row: ClarificationRequest) -> dict:
    return fields(
        row,
        "id",
        "org_id",
        "site_id",
        "contract_id",
        "invoice_line_id",
        "finding_id",
        "work_record_id",
        "statutory_instrument_id",
        "linked_change_request_id",
        "subject",
        "category",
        "question",
        "context",
        "clause_reference",
        "status",
        "priority",
        "operational_impact",
        "financial_impact_amount",
        "requester_id",
        "assigned_to_id",
        "responder_id",
        "responded_at",
        "response",
        "response_document_refs",
        "resolution_summary",
        "resolved_by",
        "resolved_at",
        "closed_at",
        "due_at",
        "revision",
        "created_at",
        "updated_at",
    )


def _si_out(row: StatutoryInstrument) -> dict:
    return {
        **fields(
            row,
            "id",
            "org_id",
            "site_id",
            "title",
            "si_number",
            "si_year",
            "issuing_authority",
            "enabling_act",
            "publication_date",
            "effective_date",
            "status",
            "verification_status",
            "source_url",
            "source_file_ref",
            "retrieved_at",
            "source_verified_by",
            "source_verified_at",
            "language",
            "document_version",
            "tags",
            "supersedes_id",
            "relationship_type",
            "applicability_status",
            "applicability_reviewer_id",
            "applicability_rationale",
            "applicability_reviewed_at",
            "registered_by",
            "revision",
            "created_at",
            "updated_at",
        ),
        "legal_disclaimer": (
            "Applicability and legal interpretation require authorised "
            "professional review. MineAssure does not determine legal compliance."
        ),
    }


def _due_info(due_at, now: datetime | None = None) -> tuple[str, int | None]:
    if due_at is None:
        return "no_due_date", None
    current = now or datetime.now(UTC)
    due = due_at if due_at.tzinfo else due_at.replace(tzinfo=UTC)
    days = (due.date() - current.date()).days
    if days < 0:
        return "overdue", days
    if days <= 30:
        return "due_soon", days
    return "current", days


def _obligation_out(row: RegulatoryObligation) -> dict:
    bucket, days = _due_info(row.due_at)
    return {
        **fields(
            row,
            "id",
            "org_id",
            "site_id",
            "statutory_instrument_id",
            "provision_ref",
            "summary",
            "responsible_owner_id",
            "control_owner_id",
            "activity",
            "contractor_id",
            "asset_ref",
            "required_evidence",
            "review_frequency_days",
            "due_at",
            "status",
            "evidence_status",
            "evidence_refs",
            "impact_review_required",
            "last_reviewed_at",
            "revision",
            "created_by",
            "created_at",
            "updated_at",
        ),
        "due_bucket": bucket,
        "days_until_due": days,
    }


def _history(db: Session, user, row) -> list[dict]:
    scope(db, user, row.org_id, row.site_id)
    events = (
        db.query(AuditEvent)
        .filter_by(entity_id=row.id)
        .order_by(AuditEvent.created_at, AuditEvent.id)
        .all()
    )
    return [
        fields(e, "id", "actor_id", "action", "new_value", "request_id", "created_at")
        for e in events
    ]


@router.post("/change-requests")
def create_change_request(
    body: ChangeIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    scope(
        db,
        user,
        body.org_id,
        body.site_id,
        "contract_preparer",
        "operations_verifier",
        "ap_analyst",
        "tenant_admin",
    )
    contract = _contract_checked(db, body.contract_id, body.org_id, body.site_id)
    if body.rate_delta is not None and not body.affected_work_code:
        raise HTTPException(422, "An affected work code is required with a rate delta")
    currency = None
    if body.cost_currency:
        from app.currencies import CurrencyError, normalize_currency

        try:
            currency = normalize_currency(body.cost_currency)
        except CurrencyError as exc:
            raise HTTPException(422, str(exc)) from exc
    row = ChangeRequest(
        org_id=body.org_id,
        site_id=body.site_id,
        contract_id=contract.id,
        title=body.title,
        category=body.category,
        status="draft",
        current_state=body.current_state,
        proposed_change=body.proposed_change,
        reason=body.reason,
        urgency=body.urgency,
        requested_effective_at=body.requested_effective_at,
        cost_impact_amount=body.cost_impact_amount,
        cost_currency=currency,
        quantity_delta=body.quantity_delta,
        affected_work_code=body.affected_work_code,
        rate_delta=body.rate_delta,
        schedule_impact=body.schedule_impact,
        technical_impact=body.technical_impact,
        safety_impact=body.safety_impact,
        environment_impact=body.environment_impact,
        operational_impact=body.operational_impact,
        regulatory_impact=body.regulatory_impact,
        risk_assessment=body.risk_assessment,
        alternatives=body.alternatives,
        implementation_plan=body.implementation_plan,
        rollback_plan=body.rollback_plan,
        supporting_document_refs=body.supporting_document_refs,
        requester_id=user.id,
    )
    db.add(row)
    db.flush()
    audit(
        db,
        user,
        row,
        "change_request.created",
        {"contract_id": row.contract_id, "title": row.title},
    )
    db.commit()
    return _change_out(row)


@router.get("/change-requests")
def change_requests(
    org_id: str,
    site_id: str,
    q: str | None = None,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    query = db.query(ChangeRequest).filter_by(org_id=org_id, site_id=site_id)
    if q:
        pattern = f"%{q}%"
        query = query.filter(
            or_(
                ChangeRequest.title.ilike(pattern),
                ChangeRequest.proposed_change.ilike(pattern),
                ChangeRequest.reason.ilike(pattern),
                ChangeRequest.category.ilike(pattern),
            )
        )
    rows = (
        query.order_by(ChangeRequest.created_at.desc(), ChangeRequest.id)
        .limit(200)
        .all()
    )
    return [_change_out(row) for row in rows]


@router.get("/change-requests/{request_id}")
def change_request(
    request_id: str, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    row = db.get(ChangeRequest, request_id)
    entity_scope(db, user, row)
    return _change_out(row)


@router.get("/change-requests/{request_id}/history")
def change_history(
    request_id: str, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    row = db.get(ChangeRequest, request_id)
    if row is None:
        raise HTTPException(404, "Change request not found")
    return _history(db, user, row)


def _implement_change(db: Session, user, row: ChangeRequest, note: str | None) -> None:
    db.query(Contract).filter_by(id=row.contract_id).with_for_update().one()
    latest = (
        db.query(ContractVersion)
        .filter_by(contract_id=row.contract_id, status="approved")
        .order_by(ContractVersion.version_no.desc())
        .first()
    )
    if latest is None:
        raise HTTPException(
            409, "An approved contract version is required before implementation"
        )
    effective_from = row.requested_effective_at or latest.effective_from + timedelta(
        days=1
    )
    if effective_from.tzinfo is None:
        effective_from = effective_from.replace(tzinfo=UTC)
    if latest.effective_from.tzinfo is None:
        latest_start = latest.effective_from.replace(tzinfo=UTC)
    else:
        latest_start = latest.effective_from
    if effective_from <= latest_start:
        raise HTTPException(
            409,
            "Requested effective date must be after the current approved version start",
        )
    source_rates = db.query(RateLine).filter_by(contract_version_id=latest.id).all()
    if row.affected_work_code and not any(
        rate.work_code == row.affected_work_code for rate in source_rates
    ):
        raise HTTPException(
            409, "Affected work code is not on the approved contract version"
        )
    if row.affected_work_code and row.rate_delta is not None:
        for rate in source_rates:
            if (
                rate.work_code == row.affected_work_code
                and rate.rate + row.rate_delta < 0
            ):
                raise HTTPException(
                    422, "Rate delta would make the approved rate negative"
                )
    max_version = (
        db.query(ContractVersion)
        .filter_by(contract_id=row.contract_id)
        .order_by(ContractVersion.version_no.desc())
        .first()
    )
    new_version = ContractVersion(
        contract_id=row.contract_id,
        version_no=(max_version.version_no + 1 if max_version else 1),
        status="approved",
        effective_from=effective_from,
        effective_to=None,
        currency=latest.currency,
        pricing_type=latest.pricing_type,
        lifecycle_status="active",
        tax_treatment=getattr(latest, "tax_treatment", "none") or "none",
        tax_rate_percent=getattr(latest, "tax_rate_percent", 0) or 0,
        approved_by=row.decision_by or user.id,
        approved_at=row.decision_at or datetime.now(UTC),
        created_by=user.id,
    )
    db.add(new_version)
    db.flush()
    for rate in source_rates:
        new_rate = rate.rate
        if (
            row.affected_work_code
            and rate.work_code == row.affected_work_code
            and row.rate_delta is not None
        ):
            new_rate = rate.rate + row.rate_delta
        db.add(
            RateLine(
                contract_version_id=new_version.id,
                work_code=rate.work_code,
                unit=rate.unit,
                rate=new_rate,
                cap_hours=rate.cap_hours,
                minimum_hours=rate.minimum_hours,
                standby_rate=rate.standby_rate,
                standby_explicit=rate.standby_explicit,
                minimum_explicit=rate.minimum_explicit,
                effective_from=rate.effective_from,
                effective_to=rate.effective_to,
            )
        )
    variation = ContractVariation(
        contract_id=row.contract_id,
        contract_version_id=new_version.id,
        status="approved",
        description=f"{row.title}: {row.proposed_change}"[:2000],
        rate_delta=row.rate_delta,
        approved_by=row.decision_by or user.id,
        approved_at=row.decision_at or datetime.now(UTC),
    )
    db.add(variation)
    db.flush()
    row.variation_id = variation.id
    row.resulting_version_id = new_version.id


@router.post("/change-requests/{request_id}/transition")
def transition_change_request(
    request_id: str,
    body: ChangeTransitionIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.query(ChangeRequest).filter_by(id=request_id).with_for_update().first()
    if row is None:
        raise HTTPException(404, "Change request not found")
    scope(db, user, row.org_id, row.site_id, *CHANGE_TRANSITION_ROLES[body.status])
    if body.expected_revision != row.revision:
        raise HTTPException(
            409, "Stale change request revision; refresh before deciding"
        )
    if body.status not in CHANGE_TRANSITIONS.get(row.status, set()):
        raise HTTPException(
            409, f"Cannot move a change request from {row.status} to {body.status}"
        )
    if body.status in ("approved", "rejected") and user.id == row.requester_id:
        raise HTTPException(
            403, "The requester cannot approve or reject their own change"
        )
    if body.status == "approved" and _senior_approval_required(db, row):
        roles = set(effective_roles(user, row.org_id, row.site_id))
        if not ({"finance_approver", "tenant_admin"} & roles):
            raise HTTPException(
                403,
                "This change exceeds the configured senior approval threshold and requires a finance approver or tenant administrator",
            )
    if body.status == "implemented" and row.decision_by and user.id == row.decision_by:
        raise HTTPException(
            403, "Implementation requires a distinct actor from the approver"
        )
    reviewer = None
    if body.assigned_reviewer_id:
        reviewer = _active_user(db, body.assigned_reviewer_id, "Assigned reviewer")
        if reviewer.id == row.requester_id:
            raise HTTPException(422, "The requester cannot be the assigned reviewer")
    note = body.note.strip() if body.note else None
    if body.status in ("approved", "rejected") and not (note or body.decision_notes):
        raise HTTPException(
            422, "A decision note is required to approve or reject a change"
        )
    if body.status == "implemented":
        _implement_change(db, user, row, note)
    if reviewer:
        row.assigned_reviewer_id = reviewer.id
    if body.status in ("approved", "rejected"):
        row.decision_by = user.id
        row.decision_at = datetime.now(UTC)
        row.decision_notes = body.decision_notes or note
    row.status = body.status
    row.revision += 1
    if body.status == "submitted" and row.assigned_reviewer_id:
        _notify(
            db,
            row,
            row.assigned_reviewer_id,
            "change_submitted",
            f"Change review requested: {row.title}",
            f"change:{row.id}:submitted:{row.revision}",
        )
    elif body.status == "approval_pending":
        _notify_role_holders(
            db,
            row,
            ("contract_approver", "finance_approver", "tenant_admin"),
            "change_approval_pending",
            f"Change approval pending: {row.title}",
            f"change:{row.id}:pending:{row.revision}",
        )
    elif body.status == "clarification_required":
        if row.assigned_reviewer_id:
            _notify(
                db,
                row,
                row.assigned_reviewer_id,
                "change_clarification_required",
                f"Clarification required: {row.title}",
                f"change:{row.id}:clarification:{row.revision}",
            )
        else:
            _notify_role_holders(
                db,
                row,
                ("contract_approver", "tenant_admin"),
                "change_clarification_required",
                f"Clarification required: {row.title}",
                f"change:{row.id}:clarification:{row.revision}",
            )
    elif body.status in ("approved", "rejected", "implemented"):
        _notify(
            db,
            row,
            row.requester_id,
            f"change_{body.status}",
            f"Change {body.status}: {row.title}",
            f"change:{row.id}:{body.status}:{row.revision}",
        )
    audit(
        db,
        user,
        row,
        f"change_request.{body.status}",
        {
            "note": note,
            "assigned_reviewer_id": row.assigned_reviewer_id,
            "variation_id": row.variation_id,
            "resulting_version_id": row.resulting_version_id,
            "revision": row.revision,
        },
    )
    db.commit()
    return _change_out(row)


@router.post("/clarification-requests")
def create_clarification(
    body: ClarificationIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    scope(
        db,
        user,
        body.org_id,
        body.site_id,
        "contract_preparer",
        "operations_verifier",
        "ap_analyst",
        "finance_approver",
        "tenant_admin",
    )
    if body.contract_id:
        _contract_checked(db, body.contract_id, body.org_id, body.site_id)
    if body.invoice_line_id:
        line = db.get(InvoiceLine, body.invoice_line_id)
        from app.models import Invoice

        invoice = db.get(Invoice, line.invoice_id) if line else None
        if invoice is None or (invoice.org_id, invoice.site_id) != (
            body.org_id,
            body.site_id,
        ):
            raise HTTPException(404, "Invoice line not found")
    if body.finding_id and db.get(Finding, body.finding_id) is None:
        raise HTTPException(404, "Finding not found")
    if body.work_record_id:
        record = db.get(WorkRecord, body.work_record_id)
        if record is None or (record.org_id, record.site_id) != (
            body.org_id,
            body.site_id,
        ):
            raise HTTPException(404, "Work record not found")
    if body.statutory_instrument_id:
        instrument = db.get(StatutoryInstrument, body.statutory_instrument_id)
        if instrument is None or instrument.org_id != body.org_id:
            raise HTTPException(404, "Statutory instrument not found")
    if body.linked_change_request_id:
        linked = db.get(ChangeRequest, body.linked_change_request_id)
        if linked is None or (linked.org_id, linked.site_id) != (
            body.org_id,
            body.site_id,
        ):
            raise HTTPException(404, "Linked change request not found")
    row = ClarificationRequest(
        org_id=body.org_id,
        site_id=body.site_id,
        contract_id=body.contract_id,
        invoice_line_id=body.invoice_line_id,
        finding_id=body.finding_id,
        work_record_id=body.work_record_id,
        statutory_instrument_id=body.statutory_instrument_id,
        linked_change_request_id=body.linked_change_request_id,
        subject=body.subject,
        category=body.category,
        question=body.question,
        context=body.context,
        clause_reference=body.clause_reference,
        status="draft",
        priority=body.priority,
        operational_impact=body.operational_impact,
        financial_impact_amount=body.financial_impact_amount,
        requester_id=user.id,
        due_at=body.due_at,
    )
    db.add(row)
    db.flush()
    audit(
        db,
        user,
        row,
        "clarification.created",
        {"subject": row.subject, "category": row.category},
    )
    db.commit()
    return _clarification_out(row)


@router.get("/clarification-requests")
def clarification_requests(
    org_id: str,
    site_id: str,
    q: str | None = None,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    query = db.query(ClarificationRequest).filter_by(org_id=org_id, site_id=site_id)
    if q:
        pattern = f"%{q}%"
        query = query.filter(
            or_(
                ClarificationRequest.subject.ilike(pattern),
                ClarificationRequest.question.ilike(pattern),
                ClarificationRequest.category.ilike(pattern),
                ClarificationRequest.clause_reference.ilike(pattern),
            )
        )
    rows = (
        query.order_by(ClarificationRequest.created_at.desc(), ClarificationRequest.id)
        .limit(200)
        .all()
    )
    return [_clarification_out(row) for row in rows]


@router.get("/clarification-requests/{request_id}")
def clarification_request(
    request_id: str, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    row = db.get(ClarificationRequest, request_id)
    entity_scope(db, user, row)
    return _clarification_out(row)


@router.get("/clarification-requests/{request_id}/history")
def clarification_history(
    request_id: str, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    row = db.get(ClarificationRequest, request_id)
    if row is None:
        raise HTTPException(404, "Clarification request not found")
    return _history(db, user, row)


def _clarification_roles(
    status: str, row: ClarificationRequest, user
) -> tuple[str, ...]:
    if status == "assigned":
        return ("contract_preparer", "contract_approver", "ap_analyst", "tenant_admin")
    if status == "response_received":
        return (
            "contract_preparer",
            "contract_approver",
            "operations_verifier",
            "ap_analyst",
            "finance_approver",
            "tenant_admin",
        )
    if status == "under_review":
        return ("contract_preparer", "contract_approver", "ap_analyst", "tenant_admin")
    if status == "resolved":
        return ("contract_approver", "finance_approver", "tenant_admin")
    if status == "escalated":
        return (
            "contract_preparer",
            "contract_approver",
            "ap_analyst",
            "finance_approver",
            "tenant_admin",
        )
    if status == "closed":
        return (
            "contract_preparer",
            "contract_approver",
            "ap_analyst",
            "finance_approver",
            "tenant_admin",
        )
    return (
        "contract_preparer",
        "operations_verifier",
        "ap_analyst",
        "contract_approver",
        "finance_approver",
        "tenant_admin",
    )


@router.post("/clarification-requests/{request_id}/transition")
def transition_clarification(
    request_id: str,
    body: ClarificationTransitionIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(ClarificationRequest)
        .filter_by(id=request_id)
        .with_for_update()
        .first()
    )
    if row is None:
        raise HTTPException(404, "Clarification request not found")
    scope(
        db, user, row.org_id, row.site_id, *_clarification_roles(body.status, row, user)
    )
    if body.expected_revision != row.revision:
        raise HTTPException(
            409, "Stale clarification revision; refresh before deciding"
        )
    if body.status not in CLARIFICATION_TRANSITIONS.get(row.status, set()):
        raise HTTPException(
            409, f"Cannot move a clarification from {row.status} to {body.status}"
        )
    note = body.note.strip() if body.note else None
    if body.status == "assigned":
        assignee_id = body.assigned_to_id or row.assigned_to_id
        if not assignee_id:
            raise HTTPException(422, "An assigned user is required")
        assignee = _active_user(db, assignee_id, "Assigned user")
        if assignee.id == row.requester_id:
            raise HTTPException(
                422,
                "The requester cannot be assigned to answer their own clarification",
            )
        row.assigned_to_id = assignee.id
    if body.status == "response_received":
        if row.assigned_to_id != user.id and "tenant_admin" not in effective_roles(
            user, row.org_id, row.site_id
        ):
            raise HTTPException(403, "Only the assigned user can record the response")
        response = (body.response or note or "").strip()
        if len(response) < 3:
            raise HTTPException(422, "A response is required")
        row.response = response
        if body.response_document_refs:
            row.response_document_refs = body.response_document_refs
        row.responder_id = user.id
        row.responded_at = datetime.now(UTC)
    if body.status == "resolved":
        summary = (body.resolution_summary or note or "").strip()
        if len(summary) < 3:
            raise HTTPException(422, "A resolution summary is required")
        if row.responder_id and user.id == row.responder_id:
            raise HTTPException(403, "The responder cannot resolve their own response")
        row.resolution_summary = summary
        row.resolved_by = user.id
        row.resolved_at = datetime.now(UTC)
    if body.status == "closed":
        row.closed_at = datetime.now(UTC)
        if note:
            row.resolution_summary = (
                note
                if not row.resolution_summary
                else f"{row.resolution_summary}\n{note}"
            )
    if body.status == "assigned" and row.status == "under_review" and note:
        prefix = f"Challenge: {note}"
        row.resolution_summary = (
            prefix
            if not row.resolution_summary
            else f"{row.resolution_summary}\n{prefix}"
        )
    row.status = body.status
    row.revision += 1
    if body.status == "assigned" and row.assigned_to_id:
        _notify(
            db,
            row,
            row.assigned_to_id,
            "clarification_assigned",
            f"Clarification assigned: {row.subject}",
            f"clarification:{row.id}:assigned:{row.revision}",
        )
    elif body.status == "response_received":
        _notify(
            db,
            row,
            row.requester_id,
            "clarification_response",
            f"Clarification response received: {row.subject}",
            f"clarification:{row.id}:response:{row.revision}",
        )
    elif body.status == "resolved":
        _notify(
            db,
            row,
            row.requester_id,
            "clarification_resolved",
            f"Clarification resolved: {row.subject}",
            f"clarification:{row.id}:resolved:{row.revision}",
        )
    elif body.status == "escalated":
        target = row.assigned_to_id
        if target:
            _notify(
                db,
                row,
                target,
                "clarification_escalated",
                f"Clarification escalated: {row.subject}",
                f"clarification:{row.id}:escalated:{row.revision}",
            )
        else:
            _notify_role_holders(
                db,
                row,
                ("contract_approver", "finance_approver", "tenant_admin"),
                "clarification_escalated",
                f"Clarification escalated: {row.subject}",
                f"clarification:{row.id}:escalated:{row.revision}",
            )
    audit(
        db,
        user,
        row,
        f"clarification.{body.status}",
        {
            "note": note,
            "assigned_to_id": row.assigned_to_id,
            "responder_id": row.responder_id,
            "revision": row.revision,
        },
    )
    db.commit()
    return _clarification_out(row)


@router.post("/statutory-instruments")
def create_statutory_instrument(
    body: StatutoryInstrumentIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, body.org_id, body.site_id, "tenant_admin", "contract_approver")
    _check_source_url(body.source_url)
    now = datetime.now(UTC)
    verified = body.verification_status == "official_verified"
    row = StatutoryInstrument(
        org_id=body.org_id,
        site_id=body.site_id,
        title=body.title,
        si_number=body.si_number,
        si_year=body.si_year,
        issuing_authority=body.issuing_authority,
        enabling_act=body.enabling_act,
        publication_date=body.publication_date,
        effective_date=body.effective_date,
        status=body.status,
        verification_status=body.verification_status,
        source_url=body.source_url,
        source_file_ref=body.source_file_ref,
        retrieved_at=body.retrieved_at or now,
        source_verified_by=user.id if verified else None,
        source_verified_at=now if verified else None,
        language=body.language,
        document_version=body.document_version,
        tags=body.tags,
        registered_by=user.id,
    )
    db.add(row)
    db.flush()
    audit(
        db,
        user,
        row,
        "statutory_instrument.registered",
        {
            "si_number": row.si_number,
            "si_year": row.si_year,
            "verification_status": row.verification_status,
        },
    )
    db.commit()
    return _si_out(row)


@router.get("/statutory-instruments")
def statutory_instruments(
    org_id: str,
    site_id: str | None = None,
    q: str | None = None,
    applicability_status: str | None = None,
    verification_status: str | None = None,
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _si_scope(db, user, org_id, site_id)
    query = db.query(StatutoryInstrument).filter_by(org_id=org_id)
    if site_id:
        query = query.filter(
            or_(
                StatutoryInstrument.site_id == site_id,
                StatutoryInstrument.site_id.is_(None),
            )
        )
    if applicability_status:
        query = query.filter_by(applicability_status=applicability_status)
    if verification_status:
        query = query.filter_by(verification_status=verification_status)
    if q:
        pattern = f"%{q}%"
        query = query.filter(
            or_(
                StatutoryInstrument.title.ilike(pattern),
                StatutoryInstrument.si_number.ilike(pattern),
                StatutoryInstrument.issuing_authority.ilike(pattern),
                StatutoryInstrument.enabling_act.ilike(pattern),
                StatutoryInstrument.tags.ilike(pattern),
                cast(StatutoryInstrument.si_year, SAString).ilike(pattern),
            )
        )
    rows = (
        query.order_by(StatutoryInstrument.created_at.desc(), StatutoryInstrument.id)
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [_si_out(row) for row in rows]


@router.get("/statutory-instruments/{instrument_id}")
def statutory_instrument(
    instrument_id: str, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    row = db.get(StatutoryInstrument, instrument_id)
    if row is None:
        raise HTTPException(404, "Statutory instrument not found")
    _si_scope(db, user, row.org_id, row.site_id)
    obligations = (
        db.query(RegulatoryObligation).filter_by(statutory_instrument_id=row.id).all()
    )
    superseded_by = db.query(StatutoryInstrument).filter_by(supersedes_id=row.id).all()
    supersedes = (
        db.get(StatutoryInstrument, row.supersedes_id) if row.supersedes_id else None
    )
    return {
        **_si_out(row),
        "obligations": [_obligation_out(item) for item in obligations],
        "supersedes": _si_out(supersedes) if supersedes else None,
        "superseded_by": [_si_out(item) for item in superseded_by],
    }


@router.post("/statutory-instruments/{instrument_id}/amendments")
def create_statutory_amendment(
    instrument_id: str,
    body: StatutoryAmendmentIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    old = db.get(StatutoryInstrument, instrument_id)
    if old is None:
        raise HTTPException(404, "Statutory instrument not found")
    _si_scope(db, user, old.org_id, old.site_id, "tenant_admin", "contract_approver")
    _check_source_url(body.source_url)
    now = datetime.now(UTC)
    verified = body.verification_status == "official_verified"
    row = StatutoryInstrument(
        org_id=old.org_id,
        site_id=old.site_id,
        title=body.title,
        si_number=body.si_number,
        si_year=body.si_year,
        issuing_authority=body.issuing_authority or old.issuing_authority,
        enabling_act=body.enabling_act or old.enabling_act,
        publication_date=body.publication_date,
        effective_date=body.effective_date,
        status=body.status,
        verification_status=body.verification_status,
        source_url=body.source_url,
        source_file_ref=body.source_file_ref,
        retrieved_at=body.retrieved_at or now,
        source_verified_by=user.id if verified else None,
        source_verified_at=now if verified else None,
        language=body.language or old.language,
        document_version=body.document_version,
        tags=body.tags or old.tags,
        supersedes_id=old.id,
        relationship_type=body.relationship_type,
        registered_by=user.id,
    )
    db.add(row)
    db.flush()
    audit(
        db,
        user,
        row,
        "statutory_instrument.amendment_registered",
        {"supersedes_id": old.id, "relationship_type": body.relationship_type},
    )
    obligations = (
        db.query(RegulatoryObligation)
        .filter_by(statutory_instrument_id=old.id)
        .with_for_update()
        .all()
    )
    for obligation in obligations:
        obligation.impact_review_required = True
        obligation.revision += 1
        for recipient in {
            obligation.responsible_owner_id,
            obligation.control_owner_id,
        }:
            if recipient:
                _notify(
                    db,
                    obligation,
                    recipient,
                    "obligation_impact_review",
                    f"Impact review required: {obligation.provision_ref}",
                    f"obligation:{obligation.id}:impact:{row.id}:{recipient}",
                )
        audit(
            db,
            user,
            obligation,
            "regulatory_obligation.impact_review_required",
            {"new_statutory_instrument_id": row.id},
        )
        _create_impact_task(
            db,
            user,
            new_instrument=row,
            superseded_instrument_id=old.id,
            subject_type="obligation",
            subject_id=obligation.id,
            title=f"Review obligation {obligation.provision_ref} against {row.si_number} {row.si_year}",
            assignee_user_id=obligation.responsible_owner_id
            or obligation.control_owner_id
            or obligation.created_by,
            due_at=obligation.due_at or datetime.now(UTC) + timedelta(days=14),
            obligation_id=obligation.id,
        )
    contract_query = db.query(Contract).filter_by(org_id=old.org_id)
    if old.site_id:
        contract_query = contract_query.filter_by(site_id=old.site_id)
    approver_by_contract: dict[str, str | None] = {}
    for contract in contract_query.all():
        latest_approved = (
            db.query(ContractVersion)
            .filter_by(contract_id=contract.id, status="approved")
            .order_by(ContractVersion.version_no.desc())
            .first()
        )
        assignee = (
            latest_approved.approved_by or latest_approved.created_by
            if latest_approved
            else None
        )
        approver_by_contract[contract.id] = assignee
        _create_impact_task(
            db,
            user,
            new_instrument=row,
            superseded_instrument_id=old.id,
            subject_type="contract",
            subject_id=contract.id,
            title=f"Review contract impact of {row.si_number} {row.si_year}: {contract.title}",
            assignee_user_id=assignee,
            due_at=datetime.now(UTC) + timedelta(days=14),
            contract_id=contract.id,
        )
    finding_query = (
        db.query(Finding)
        .join(InvoiceLine, Finding.invoice_line_id == InvoiceLine.id)
        .join(Invoice, InvoiceLine.invoice_id == Invoice.id)
        .filter(Invoice.org_id == old.org_id, Finding.status == "open")
    )
    if old.site_id:
        finding_query = finding_query.filter(Invoice.site_id == old.site_id)
    for finding in finding_query.limit(100).all():
        invoice_line = db.get(InvoiceLine, finding.invoice_line_id)
        invoice = db.get(Invoice, invoice_line.invoice_id) if invoice_line else None
        if invoice is None:
            continue
        case = db.query(Case).filter_by(finding_id=finding.id).first()
        assignee = (
            case.assignee_id
            if case and case.assignee_id
            else approver_by_contract.get(invoice.contract_id)
        )
        _create_impact_task(
            db,
            user,
            new_instrument=row,
            superseded_instrument_id=old.id,
            subject_type="finding",
            subject_id=finding.id,
            title=f"Review open finding {finding.rule_code} against {row.si_number} {row.si_year}",
            assignee_user_id=assignee,
            due_at=datetime.now(UTC) + timedelta(days=14),
            contract_id=invoice.contract_id,
            finding_id=finding.id,
        )
    db.commit()
    return _si_out(row)


@router.post("/statutory-instruments/{instrument_id}/applicability")
def assess_applicability(
    instrument_id: str,
    body: ApplicabilityIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(StatutoryInstrument)
        .filter_by(id=instrument_id)
        .with_for_update()
        .first()
    )
    if row is None:
        raise HTTPException(404, "Statutory instrument not found")
    _si_scope(db, user, row.org_id, row.site_id, "tenant_admin", "contract_approver")
    if body.expected_revision != row.revision:
        raise HTTPException(
            409, "Stale statutory instrument revision; refresh before deciding"
        )
    rationale = body.rationale.strip() if body.rationale else None
    if (
        body.applicability_status
        in (
            "considered_applicable",
            "considered_not_applicable",
            "requires_legal_review",
        )
        and not rationale
    ):
        raise HTTPException(
            422, "A rationale is required for this applicability assessment"
        )
    row.applicability_status = body.applicability_status
    row.applicability_rationale = rationale
    row.applicability_reviewer_id = user.id
    row.applicability_reviewed_at = datetime.now(UTC)
    row.revision += 1
    audit(
        db,
        user,
        row,
        "statutory_instrument.applicability_assessed",
        {"applicability_status": row.applicability_status, "rationale": rationale},
    )
    db.commit()
    return _si_out(row)


@router.post("/statutory-instruments/{instrument_id}/verify-source")
def verify_statutory_source(
    instrument_id: str,
    body: VerifySourceIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(StatutoryInstrument)
        .filter_by(id=instrument_id)
        .with_for_update()
        .first()
    )
    if row is None:
        raise HTTPException(404, "Statutory instrument not found")
    _si_scope(db, user, row.org_id, row.site_id, "tenant_admin")
    if body.expected_revision != row.revision:
        raise HTTPException(
            409, "Stale statutory instrument revision; refresh before deciding"
        )
    if body.verification_status == "official_verified" and not (
        row.source_url or row.source_file_ref
    ):
        raise HTTPException(
            422,
            "An official source URL or source file reference is required before official verification",
        )
    row.verification_status = body.verification_status
    if body.verification_status == "official_verified":
        row.source_verified_by = user.id
        row.source_verified_at = datetime.now(UTC)
    else:
        row.source_verified_by = None
        row.source_verified_at = None
    row.revision += 1
    audit(
        db,
        user,
        row,
        "statutory_instrument.source_verified",
        {"verification_status": row.verification_status},
    )
    db.commit()
    return _si_out(row)


@router.post("/regulatory-obligations")
def create_obligation(
    body: ObligationIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    _si_scope(db, user, body.org_id, body.site_id, "tenant_admin", "contract_approver")
    instrument = db.get(StatutoryInstrument, body.statutory_instrument_id)
    if instrument is None or instrument.org_id != body.org_id:
        raise HTTPException(404, "Statutory instrument not found")
    if body.contractor_id:
        contractor = db.get(Contractor, body.contractor_id)
        if contractor is None or contractor.org_id != body.org_id:
            raise HTTPException(404, "Contractor not found")
    _active_user(db, body.responsible_owner_id, "Responsible owner")
    _active_user(db, body.control_owner_id, "Control owner")
    row = RegulatoryObligation(
        org_id=body.org_id,
        site_id=body.site_id,
        statutory_instrument_id=instrument.id,
        provision_ref=body.provision_ref,
        summary=body.summary,
        responsible_owner_id=body.responsible_owner_id,
        control_owner_id=body.control_owner_id,
        activity=body.activity,
        contractor_id=body.contractor_id,
        asset_ref=body.asset_ref,
        required_evidence=body.required_evidence,
        review_frequency_days=body.review_frequency_days,
        due_at=body.due_at,
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    for recipient in {row.responsible_owner_id, row.control_owner_id}:
        if recipient:
            _notify(
                db,
                row,
                recipient,
                "obligation_assigned",
                f"Obligation mapped: {row.provision_ref}",
                f"obligation:{row.id}:created:{recipient}",
            )
    audit(
        db,
        user,
        row,
        "regulatory_obligation.created",
        {
            "statutory_instrument_id": row.statutory_instrument_id,
            "provision_ref": row.provision_ref,
        },
    )
    db.commit()
    return _obligation_out(row)


@router.get("/regulatory-obligations")
def regulatory_obligations(
    org_id: str,
    site_id: str | None = None,
    statutory_instrument_id: str | None = None,
    impact_review_required: bool | None = None,
    q: str | None = None,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _si_scope(db, user, org_id, site_id)
    query = db.query(RegulatoryObligation).filter_by(org_id=org_id)
    if site_id:
        query = query.filter(
            or_(
                RegulatoryObligation.site_id == site_id,
                RegulatoryObligation.site_id.is_(None),
            )
        )
    if statutory_instrument_id:
        query = query.filter_by(statutory_instrument_id=statutory_instrument_id)
    if impact_review_required is not None:
        query = query.filter_by(impact_review_required=impact_review_required)
    if q:
        pattern = f"%{q}%"
        query = query.filter(
            or_(
                RegulatoryObligation.provision_ref.ilike(pattern),
                RegulatoryObligation.summary.ilike(pattern),
                RegulatoryObligation.activity.ilike(pattern),
            )
        )
    rows = (
        query.order_by(
            RegulatoryObligation.due_at.asc().nulls_last(),
            RegulatoryObligation.created_at.desc(),
        )
        .limit(200)
        .all()
    )
    return [_obligation_out(row) for row in rows]


@router.patch("/regulatory-obligations/{obligation_id}")
def update_obligation(
    obligation_id: str,
    body: ObligationUpdateIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(RegulatoryObligation)
        .filter_by(id=obligation_id)
        .with_for_update()
        .first()
    )
    if row is None:
        raise HTTPException(404, "Regulatory obligation not found")
    _si_scope(
        db,
        user,
        row.org_id,
        row.site_id,
        "tenant_admin",
        "contract_approver",
        "operations_verifier",
    )
    if body.expected_revision != row.revision:
        raise HTTPException(409, "Stale obligation revision; refresh before deciding")
    _active_user(
        db, body.responsible_owner_id, "Responsible owner"
    ) if body.responsible_owner_id else None
    _active_user(
        db, body.control_owner_id, "Control owner"
    ) if body.control_owner_id else None
    row.status = body.status
    row.evidence_status = body.evidence_status
    if body.evidence_refs is not None:
        row.evidence_refs = body.evidence_refs
    if body.due_at is not None:
        row.due_at = body.due_at
    if body.responsible_owner_id is not None:
        row.responsible_owner_id = body.responsible_owner_id
    if body.control_owner_id is not None:
        row.control_owner_id = body.control_owner_id
    cleared = False
    if body.clear_impact_review and row.impact_review_required:
        row.impact_review_required = False
        cleared = True
    if body.evidence_status == "reviewed" or body.status == "closed" or cleared:
        row.last_reviewed_at = datetime.now(UTC)
    row.revision += 1
    audit(
        db,
        user,
        row,
        "regulatory_obligation.updated",
        {
            "status": row.status,
            "evidence_status": row.evidence_status,
            "impact_review_cleared": cleared,
            "note": body.note,
        },
    )
    db.commit()
    return _obligation_out(row)


class ApprovalPolicyIn(Scoped):
    change_threshold_amount: Decimal | None = Field(default=None, ge=0)
    threshold_currency: str | None = Field(default=None, max_length=3)
    senior_approval_required_above_threshold: bool = False


def _policy_out(row: ApprovalPolicy | None, org_id: str, site_id: str) -> dict:
    if row is None:
        return {
            "exists": False,
            "org_id": org_id,
            "site_id": site_id,
            "change_threshold_amount": None,
            "threshold_currency": None,
            "senior_approval_required_above_threshold": False,
            "revision": 0,
        }
    return {
        **fields(
            row,
            "id",
            "org_id",
            "site_id",
            "change_threshold_amount",
            "threshold_currency",
            "senior_approval_required_above_threshold",
            "revision",
            "updated_by",
            "created_at",
            "updated_at",
        ),
        "exists": True,
    }


@router.get("/governance/approval-policy")
def get_approval_policy(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    return _policy_out(_approval_policy(db, org_id, site_id), org_id, site_id)


@router.put("/governance/approval-policy")
def put_approval_policy(
    body: ApprovalPolicyIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, body.org_id, body.site_id, "tenant_admin")
    currency = None
    if body.threshold_currency:
        try:
            currency = normalize_currency(body.threshold_currency)
        except CurrencyError as exc:
            raise HTTPException(422, str(exc)) from exc
    row = _approval_policy(db, body.org_id, body.site_id)
    if row is None:
        row = ApprovalPolicy(
            org_id=body.org_id,
            site_id=body.site_id,
            revision=0,
            updated_by=user.id,
        )
        db.add(row)
    row.change_threshold_amount = body.change_threshold_amount
    row.threshold_currency = currency
    row.senior_approval_required_above_threshold = (
        body.senior_approval_required_above_threshold
    )
    row.updated_by = user.id
    row.revision = (row.revision or 0) + 1
    db.flush()
    audit(
        db,
        user,
        row,
        "approval_policy.updated",
        {
            "change_threshold_amount": str(row.change_threshold_amount)
            if row.change_threshold_amount is not None
            else None,
            "threshold_currency": row.threshold_currency,
            "senior_approval_required_above_threshold": row.senior_approval_required_above_threshold,
        },
    )
    db.commit()
    return _policy_out(row, body.org_id, body.site_id)


def _notification_out(row: Notification) -> dict:
    return fields(
        row,
        "id",
        "org_id",
        "site_id",
        "recipient_user_id",
        "kind",
        "title",
        "body",
        "entity_type",
        "entity_id",
        "link_path",
        "read_at",
        "created_at",
    )


@router.get("/notifications")
def list_notifications(
    org_id: str,
    site_id: str | None = None,
    unread_only: bool = False,
    limit: int = Query(100, ge=1, le=200),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _si_scope(db, user, org_id, site_id)
    query = db.query(Notification).filter_by(org_id=org_id, recipient_user_id=user.id)
    if site_id:
        query = query.filter(
            or_(
                Notification.site_id == site_id,
                Notification.site_id.is_(None),
            )
        )
    if unread_only:
        query = query.filter(Notification.read_at.is_(None))
    rows = (
        query.order_by(Notification.created_at.desc(), Notification.id)
        .limit(limit)
        .all()
    )
    return [_notification_out(row) for row in rows]


@router.get("/notifications/unread-count")
def notification_unread_count(
    org_id: str,
    site_id: str | None = None,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _si_scope(db, user, org_id, site_id)
    query = (
        db.query(Notification)
        .filter_by(org_id=org_id, recipient_user_id=user.id)
        .filter(Notification.read_at.is_(None))
    )
    if site_id:
        query = query.filter(
            or_(
                Notification.site_id == site_id,
                Notification.site_id.is_(None),
            )
        )
    return {"count": query.count()}


@router.post("/notifications/{notification_id}/read")
def read_notification(
    notification_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(Notification, notification_id)
    if row is None or row.recipient_user_id != user.id:
        raise HTTPException(404, "Notification not found")
    _si_scope(db, user, row.org_id, row.site_id)
    if row.read_at is None:
        row.read_at = datetime.now(UTC)
        audit(db, user, row, "notification.read", {"kind": row.kind})
        db.commit()
    return _notification_out(row)


@router.post("/notifications/read-all")
def read_all_notifications(
    org_id: str,
    site_id: str | None = None,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _si_scope(db, user, org_id, site_id)
    query = (
        db.query(Notification)
        .filter_by(org_id=org_id, recipient_user_id=user.id)
        .filter(Notification.read_at.is_(None))
    )
    if site_id:
        query = query.filter(
            or_(
                Notification.site_id == site_id,
                Notification.site_id.is_(None),
            )
        )
    now = datetime.now(UTC)
    count = query.update({"read_at": now}, synchronize_session=False)
    db.commit()
    return {"updated": count}


def _scoped_entity_for_attachment(
    db, user, entity_type: str, entity_id: str, roles: tuple[str, ...]
):
    entity, _spec_roles = _attachment_entity(db, entity_type, entity_id)
    if entity is None:
        raise HTTPException(404, "Governance entity not found")
    if getattr(entity, "site_id", None):
        scope(db, user, entity.org_id, entity.site_id, *roles)
    else:
        _si_scope(db, user, entity.org_id, None, *roles)
    return entity


@router.post("/governance/{entity_type}/{entity_id}/attachments")
async def upload_governance_attachment(
    entity_type: str,
    entity_id: str,
    file: UploadFile = File(...),
    category: str = Form(default="supporting"),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    spec = ATTACHMENT_ENTITY_TYPES.get(entity_type)
    if spec is None:
        raise HTTPException(422, "Unsupported governance entity type for attachments")
    _model, roles = spec
    entity = _scoped_entity_for_attachment(db, user, entity_type, entity_id, roles)
    if not getattr(entity, "site_id", None):
        raise HTTPException(422, "Attachments require a site scoped governance entity")
    if category not in (
        "supporting",
        "source",
        "response",
        "evidence",
        "correspondence",
        "quotation",
        "calculation",
        "drawing",
        "other",
    ):
        raise HTTPException(422, "Unsupported attachment category")
    filename = Path(file.filename or "upload").name[:200]
    if Path(filename).suffix.lower() not in ATTACHMENT_SUFFIXES:
        raise HTTPException(
            422, "Attachment type is not supported. Use PDF, image or text files"
        )
    data = await file.read(ATTACHMENT_MAX_BYTES + 1)
    if len(data) > ATTACHMENT_MAX_BYTES:
        raise HTTPException(413, "Attachment limit is 5 MiB")
    if not data:
        raise HTTPException(422, "Attachment file is empty")
    try:
        verdict = clearance(filename, data)
    except DocumentQuarantined as exc:
        status_code = 503 if exc.verdict.status == "error" else 422
        raise HTTPException(
            status_code,
            f"Document quarantine {exc.verdict.status}, {exc.verdict.detail}",
        ) from exc
    digest = hashlib.sha256(data).hexdigest()
    file_id = uuid7_str()
    object_key = (
        f"governance/{entity.org_id}/{entity_type}/{entity_id}/{file_id}/{filename}"
    )
    try:
        get_storage().put(object_key, data, file.content_type)
    except Exception as exc:
        raise HTTPException(503, "Attachment storage is unavailable") from exc
    scanned_at = None
    if verdict.scanned_at:
        try:
            scanned_at = datetime.fromisoformat(verdict.scanned_at)
        except ValueError:
            scanned_at = None
    try:
        evidence_file = EvidenceFile(
            id=file_id,
            org_id=entity.org_id,
            site_id=getattr(entity, "site_id", None),
            uploader_id=user.id,
            object_key=object_key,
            filename=filename,
            mime_type=file.content_type,
            size_bytes=len(data),
            sha256=digest,
            scan_status=verdict.status,
            scan_engine=verdict.engine,
            scan_detail=verdict.detail or None,
            scan_signature=verdict.signature,
            scan_at=scanned_at,
        )
        db.add(evidence_file)
        db.flush()
        attachment = GovernanceAttachment(
            org_id=entity.org_id,
            site_id=entity.site_id,
            entity_type=entity_type,
            entity_id=entity.id,
            evidence_file_id=evidence_file.id,
            category=category,
            uploaded_by=user.id,
        )
        db.add(attachment)
        db.flush()
        audit(
            db,
            user,
            entity,
            "governance.attachment_added",
            {
                "attachment_id": attachment.id,
                "evidence_file_id": evidence_file.id,
                "category": category,
                "sha256": digest,
                "scan_status": verdict.status,
            },
        )
        response = _attachment_out(db, attachment)
        db.commit()
    except Exception:
        db.rollback()
        try:
            get_storage().delete(object_key)
        except Exception as cleanup_exc:  # noqa: BLE001
            import logging

            logging.getLogger("mineassure.governance").warning(
                "Attachment cleanup failed for %s: %s", object_key, cleanup_exc
            )
        raise
    return response


@router.get("/governance/{entity_type}/{entity_id}/attachments")
def list_governance_attachments(
    entity_type: str,
    entity_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if entity_type not in ATTACHMENT_ENTITY_TYPES:
        raise HTTPException(422, "Unsupported governance entity type for attachments")
    entity = _scoped_entity_for_attachment(
        db, user, entity_type, entity_id, READ_ROLES_ANY
    )
    rows = (
        db.query(GovernanceAttachment)
        .filter_by(entity_type=entity_type, entity_id=entity.id)
        .order_by(GovernanceAttachment.created_at.desc(), GovernanceAttachment.id)
        .limit(200)
        .all()
    )
    return [_attachment_out(db, row) for row in rows]


@router.get("/governance/attachments/{attachment_id}/download")
def download_governance_attachment(
    attachment_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    attachment = db.get(GovernanceAttachment, attachment_id)
    if attachment is None:
        raise HTTPException(404, "Attachment not found")
    _scoped_entity_for_attachment(
        db, user, attachment.entity_type, attachment.entity_id, READ_ROLES_ANY
    )
    file_row = db.get(EvidenceFile, attachment.evidence_file_id)
    if file_row is None:
        raise HTTPException(404, "Stored file not found")
    try:
        data = get_storage().get(file_row.object_key)
    except FileNotFoundError as exc:
        raise HTTPException(404, "Stored file not found") from exc
    safe_name = file_row.filename.replace('"', "").replace("\n", " ")
    return Response(
        data,
        media_type=file_row.mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            **digest_fields(data),
        },
    )


@router.get("/governance/export")
def export_governance(
    org_id: str,
    site_id: str,
    format: Literal["json", "csv"] = "json",
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    changes = [
        _change_out(row)
        for row in db.query(ChangeRequest)
        .filter_by(org_id=org_id, site_id=site_id)
        .order_by(ChangeRequest.created_at.desc())
        .limit(1000)
    ]
    clarifications = [
        _clarification_out(row)
        for row in db.query(ClarificationRequest)
        .filter_by(org_id=org_id, site_id=site_id)
        .order_by(ClarificationRequest.created_at.desc())
        .limit(1000)
    ]
    instruments = [
        _si_out(row)
        for row in db.query(StatutoryInstrument)
        .filter_by(org_id=org_id)
        .filter(
            or_(
                StatutoryInstrument.site_id == site_id,
                StatutoryInstrument.site_id.is_(None),
            )
        )
        .order_by(StatutoryInstrument.created_at.desc())
        .limit(1000)
    ]
    obligations = [
        _obligation_out(row)
        for row in db.query(RegulatoryObligation)
        .filter_by(org_id=org_id)
        .filter(
            or_(
                RegulatoryObligation.site_id == site_id,
                RegulatoryObligation.site_id.is_(None),
            )
        )
        .order_by(RegulatoryObligation.created_at.desc())
        .limit(1000)
    ]
    attachments = [
        _attachment_out(db, row)
        for row in db.query(GovernanceAttachment)
        .filter_by(org_id=org_id, site_id=site_id)
        .order_by(GovernanceAttachment.created_at.desc())
        .limit(1000)
    ]
    impact_tasks = [
        _task_out(row)
        for row in db.query(ImpactReviewTask)
        .filter_by(org_id=org_id)
        .filter(
            or_(
                ImpactReviewTask.site_id == site_id,
                ImpactReviewTask.site_id.is_(None),
            )
        )
        .order_by(ImpactReviewTask.created_at.desc())
        .limit(1000)
    ]
    policy = _policy_out(_approval_policy(db, org_id, site_id), org_id, site_id)
    payload = {
        "org_id": org_id,
        "site_id": site_id,
        "exported_at": datetime.now(UTC).isoformat(),
        "approval_policy": policy,
        "change_requests": changes,
        "clarification_requests": clarifications,
        "statutory_instruments": instruments,
        "regulatory_obligations": obligations,
        "attachments": attachments,
        "impact_review_tasks": impact_tasks,
        "limitations": [
            "Attachment bytes are not included in this export. Download each attachment through its authorised endpoint.",
            "Statutory applicability and legal interpretation require authorised professional review.",
        ],
    }
    if format == "json":
        content = json.dumps(payload, indent=2, sort_keys=True, default=str).encode()
        return Response(
            content,
            media_type="application/json",
            headers={
                "Content-Disposition": 'attachment; filename="mineassure-governance-export.json"',
                **digest_fields(content),
            },
        )
    import csv
    import io

    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(
        [
            "section",
            "id",
            "title",
            "status",
            "entity_type",
            "entity_id",
            "created_at",
            "updated_at",
        ]
    )
    for row in changes:
        writer.writerow(
            [
                "change_request",
                row["id"],
                row["title"],
                row["status"],
                "change_requests",
                row["id"],
                row.get("created_at"),
                row.get("updated_at"),
            ]
        )
    for row in clarifications:
        writer.writerow(
            [
                "clarification_request",
                row["id"],
                row["subject"],
                row["status"],
                "clarification_requests",
                row["id"],
                row.get("created_at"),
                row.get("updated_at"),
            ]
        )
    for row in instruments:
        writer.writerow(
            [
                "statutory_instrument",
                row["id"],
                row["title"],
                row["status"],
                "statutory_instruments",
                row["id"],
                row.get("created_at"),
                row.get("updated_at"),
            ]
        )
    for row in obligations:
        writer.writerow(
            [
                "regulatory_obligation",
                row["id"],
                row["provision_ref"],
                row["status"],
                "statutory_instruments",
                row["statutory_instrument_id"],
                row.get("created_at"),
                row.get("updated_at"),
            ]
        )
    for row in impact_tasks:
        writer.writerow(
            [
                "impact_review_task",
                row["id"],
                row["title"],
                row["status"],
                row["subject_type"],
                row["subject_id"],
                row.get("created_at"),
                row.get("updated_at"),
            ]
        )
    for row in attachments:
        writer.writerow(
            [
                "attachment",
                row["id"],
                row.get("filename") or "",
                row["category"],
                row["entity_type"],
                row["entity_id"],
                row.get("created_at"),
                "",
            ]
        )
    content = stream.getvalue().encode()
    return Response(
        content,
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="mineassure-governance-export.csv"',
            **digest_fields(content),
        },
    )


def _task_out(row: ImpactReviewTask) -> dict:
    return fields(
        row,
        "id",
        "org_id",
        "site_id",
        "statutory_instrument_id",
        "superseded_instrument_id",
        "obligation_id",
        "contract_id",
        "finding_id",
        "subject_type",
        "subject_id",
        "title",
        "status",
        "assignee_user_id",
        "due_at",
        "resolution_notes",
        "completed_by",
        "completed_at",
        "revision",
        "created_by",
        "created_at",
        "updated_at",
    )


class ImpactTaskTransitionIn(StrictModel):
    status: Literal["under_review", "completed", "withdrawn"]
    expected_revision: int = Field(ge=1)
    resolution_notes: str | None = Field(default=None, max_length=4000)


@router.get("/governance/deadlines")
def governance_deadlines(
    org_id: str,
    site_id: str,
    within_days: int = Query(30, ge=0, le=365),
    limit: int = Query(200, ge=1, le=500),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    now = datetime.now(UTC)
    horizon = now + timedelta(days=within_days)
    items = []

    def _item(kind, row, title, status, due_at, assignee):
        bucket, days = _due_info(due_at, now)
        return {
            "kind": kind,
            "id": row.id,
            "title": title,
            "status": status,
            "due_at": due_at.isoformat() if due_at else None,
            "due_bucket": bucket,
            "days_until_due": days,
            "assignee_user_id": assignee,
            "entity_type": row.__tablename__,
            "entity_id": row.id,
        }

    obligations = (
        db.query(RegulatoryObligation)
        .filter(
            RegulatoryObligation.org_id == org_id,
            RegulatoryObligation.due_at.is_not(None),
            RegulatoryObligation.due_at <= horizon,
            RegulatoryObligation.status.in_(
                ("open", "under_review", "evidence_attached")
            ),
            or_(
                RegulatoryObligation.site_id == site_id,
                RegulatoryObligation.site_id.is_(None),
            ),
        )
        .order_by(RegulatoryObligation.due_at.asc())
        .limit(limit)
        .all()
    )
    for row in obligations:
        items.append(
            _item(
                "regulatory_obligation",
                row,
                f"{row.provision_ref} · {row.summary}",
                row.status,
                row.due_at,
                row.responsible_owner_id or row.control_owner_id,
            )
        )
    clarifications = (
        db.query(ClarificationRequest)
        .filter(
            ClarificationRequest.org_id == org_id,
            ClarificationRequest.site_id == site_id,
            ClarificationRequest.due_at.is_not(None),
            ClarificationRequest.due_at <= horizon,
            ClarificationRequest.status.in_(
                (
                    "submitted",
                    "assigned",
                    "response_received",
                    "under_review",
                    "escalated",
                )
            ),
        )
        .order_by(ClarificationRequest.due_at.asc())
        .limit(limit)
        .all()
    )
    for row in clarifications:
        items.append(
            _item(
                "clarification_request",
                row,
                row.subject,
                row.status,
                row.due_at,
                row.assigned_to_id,
            )
        )
    tasks = (
        db.query(ImpactReviewTask)
        .filter(
            ImpactReviewTask.org_id == org_id,
            ImpactReviewTask.due_at.is_not(None),
            ImpactReviewTask.due_at <= horizon,
            ImpactReviewTask.status.in_(("open", "under_review")),
            or_(
                ImpactReviewTask.site_id == site_id,
                ImpactReviewTask.site_id.is_(None),
            ),
        )
        .order_by(ImpactReviewTask.due_at.asc())
        .limit(limit)
        .all()
    )
    for row in tasks:
        items.append(
            _item(
                "impact_review_task",
                row,
                row.title,
                row.status,
                row.due_at,
                row.assignee_user_id,
            )
        )
    items.sort(key=lambda item: (item["due_at"] or "", item["kind"], item["id"]))
    return {
        "org_id": org_id,
        "site_id": site_id,
        "as_of": now.isoformat(),
        "within_days": within_days,
        "count": len(items),
        "items": items[:limit],
    }


@router.get("/impact-review-tasks")
def list_impact_tasks(
    org_id: str,
    site_id: str | None = None,
    status: str | None = None,
    subject_type: str | None = None,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _si_scope(db, user, org_id, site_id)
    query = db.query(ImpactReviewTask).filter_by(org_id=org_id)
    if site_id:
        query = query.filter(
            or_(
                ImpactReviewTask.site_id == site_id,
                ImpactReviewTask.site_id.is_(None),
            )
        )
    if status:
        query = query.filter_by(status=status)
    if subject_type:
        query = query.filter_by(subject_type=subject_type)
    rows = (
        query.order_by(
            ImpactReviewTask.due_at.asc().nulls_last(),
            ImpactReviewTask.created_at.desc(),
        )
        .limit(200)
        .all()
    )
    return [_task_out(row) for row in rows]


@router.post("/impact-review-tasks/{task_id}/transition")
def transition_impact_task(
    task_id: str,
    body: ImpactTaskTransitionIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.query(ImpactReviewTask).filter_by(id=task_id).with_for_update().first()
    if row is None:
        raise HTTPException(404, "Impact review task not found")
    if row.site_id:
        scope(
            db,
            user,
            row.org_id,
            row.site_id,
            "tenant_admin",
            "contract_approver",
            "operations_verifier",
            "finance_approver",
            "ap_analyst",
        )
    else:
        _si_scope(
            db,
            user,
            row.org_id,
            None,
            "tenant_admin",
            "contract_approver",
            "operations_verifier",
            "finance_approver",
            "ap_analyst",
        )
    roles = set(effective_roles(user, row.org_id, row.site_id))
    if (
        row.assignee_user_id
        and user.id != row.assignee_user_id
        and not ({"tenant_admin", "contract_approver"} & roles)
    ):
        raise HTTPException(
            403, "Only the assignee or a senior reviewer can act on this task"
        )
    if body.expected_revision != row.revision:
        raise HTTPException(409, "Stale impact task revision; refresh before deciding")
    allowed = {
        "open": {"under_review", "completed", "withdrawn"},
        "under_review": {"completed", "withdrawn"},
        "completed": set(),
        "withdrawn": set(),
    }
    if body.status not in allowed.get(row.status, set()):
        raise HTTPException(
            409, f"Cannot move an impact task from {row.status} to {body.status}"
        )
    notes = body.resolution_notes.strip() if body.resolution_notes else None
    if body.status == "completed" and not notes:
        raise HTTPException(422, "Completion notes are required")
    row.status = body.status
    if notes:
        row.resolution_notes = notes
    if body.status == "completed":
        row.completed_by = user.id
        row.completed_at = datetime.now(UTC)
    row.revision += 1
    audit(
        db,
        user,
        row,
        f"impact_review_task.{body.status}",
        {"resolution_notes": notes, "revision": row.revision},
    )
    db.commit()
    return _task_out(row)
