"""Bounded pilot input workflows; all authority is derived from current DB grants."""

import hashlib
import json
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.auth import get_current_user, memberships_of
from app.currencies import (
    DEFAULT_CURRENCY,
    CurrencyError,
    amount_quantum,
    normalize_currency,
)
from app.db import get_db
from app.evidence_categories import require_supported_evidence_category
from app.models import (
    AuditEvent,
    Contract,
    Contractor,
    ContractVersion,
    Invoice,
    InvoiceLine,
    Membership,
    RateLine,
    ReconciliationRun,
    Site,
    User,
    WorkPackage,
    WorkRecord,
    WorkTypeConfig,
)
from app.services.access import audit, entity_scope, fields, scope
from app.services.idempotency import (
    commit_idempotent,
    enqueue_outbox,
    lookup_idempotency,
    request_payload_hash,
    store_idempotency,
)
from app.units import require_supported_unit
from app.work_types import resolve_line_description

router = APIRouter(tags=["inputs"])
Quantity = Annotated[
    Decimal,
    Field(
        gt=0, le=Decimal(1000000), max_digits=18, decimal_places=6, allow_inf_nan=False
    ),
]
Money = Annotated[
    Decimal,
    Field(
        ge=0, le=Decimal(1000000), max_digits=18, decimal_places=6, allow_inf_nan=False
    ),
]
Text = Annotated[str, Field(min_length=1, max_length=200)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Scoped(StrictModel):
    org_id: Text
    site_id: Text


class ContractIn(Scoped):
    contractor_id: Text
    title: Text
    effective_from: datetime
    effective_to: datetime | None = None
    rate: Money
    work_code: Text = "EQ-HIRE"
    unit: str = "hour"
    cap_hours: Quantity | None = None
    minimum_hours: Quantity | None = None
    minimum_explicit: bool = False
    standby_rate: Money | None = None
    standby_explicit: bool = False
    tax_treatment: Literal["none", "inclusive", "exclusive"] = "none"
    tax_rate_percent: Decimal = Field(default=Decimal(0), ge=0, le=1000)
    currency: str = DEFAULT_CURRENCY


class ContractorIn(Scoped):
    name: Text


class VersionIn(StrictModel):
    effective_from: datetime
    effective_to: datetime | None = None
    rate: Money
    work_code: Text = "EQ-HIRE"
    unit: str = "hour"
    cap_hours: Quantity | None = None
    minimum_hours: Quantity | None = None
    minimum_explicit: bool = False
    standby_rate: Money | None = None
    standby_explicit: bool = False
    tax_treatment: Literal["none", "inclusive", "exclusive"] = "none"
    tax_rate_percent: Decimal = Field(default=Decimal(0), ge=0, le=1000)


class LifecycleIn(StrictModel):
    status: Literal["under_review", "active", "suspended", "expired", "archived"]
    expected_lifecycle_status: str = Field(min_length=1, max_length=30)


def _validate_pricing(body) -> None:
    if body.minimum_explicit and body.minimum_hours is None:
        raise HTTPException(422, "An explicit minimum requires a minimum quantity")
    if body.standby_explicit and body.standby_rate is None:
        raise HTTPException(422, "An explicit standby policy requires a standby rate")
    if (
        body.cap_hours is not None
        and body.minimum_hours is not None
        and body.minimum_hours > body.cap_hours
    ):
        raise HTTPException(422, "Contract minimum cannot exceed the contract cap")


@router.post("/contractors")
def create_contractor(
    body: ContractorIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    scope(db, user, body.org_id, body.site_id, "tenant_admin")
    supplier = Contractor(org_id=body.org_id, name=body.name)
    db.add(supplier)
    db.flush()
    audit(db, user, supplier, "contractor.registered", {"name": body.name})
    db.commit()
    return fields(supplier, "id", "name")


class EvidenceIn(Scoped):
    contract_id: Text
    work_code: Text = "EQ-HIRE"
    work_reference: Text
    quantity: Quantity
    service_date: datetime
    unit: str = "hour"
    work_package_id: Text | None = None
    location_ref: Text | None = None
    equipment_ref: Text | None = None
    operator_ref: Text | None = None
    notes: str | None = Field(default=None, max_length=4000)
    source_type: str = "contractor_reported"
    evidence_category: str = "operational_record"
    source_system: Text | None = None
    source_record_id: Text | None = None
    gps_latitude: Decimal | None = Field(
        default=None, ge=Decimal(-90), le=Decimal(90), allow_inf_nan=False
    )
    gps_longitude: Decimal | None = Field(
        default=None, ge=Decimal(-180), le=Decimal(180), allow_inf_nan=False
    )
    drillhole_id: Text | None = None
    programme_id: Text | None = None
    evidence_expires_at: datetime | None = None


class LineIn(StrictModel):
    work_code: Text = "EQ-HIRE"
    service_date: datetime
    quantity: Quantity
    unit_price: Money
    work_reference: Text | None = None
    unit: str = "hour"
    description: str | None = Field(
        default=None,
        max_length=500,
        description="Derived from contract/work type when omitted; never hardcoded to an operational fact.",
    )
    drillhole_id: Text | None = None
    programme_id: Text | None = None
    external_record_id: Text | None = None


class InvoiceIn(Scoped):
    contract_id: Text
    supplier_invoice_no: Text
    lines: list[LineIn] = Field(min_length=1, max_length=500)


def utc(value):
    return value.replace(tzinfo=UTC) if value and value.tzinfo is None else value


def contract_for(db, user, contract_id, org_id, site_id, *roles):
    scope(db, user, org_id, site_id, *roles)
    contract = db.get(Contract, contract_id)
    if not contract or contract.org_id != org_id or contract.site_id != site_id:
        raise HTTPException(404, "Contract not found")
    return contract


def contract_currency(db, contract_id: str) -> str:
    """The validated currency of a contract's latest version.

    An invoice inherits it, so an invoice can never disagree with the
    contract it is billed against.
    """
    latest = (
        db.query(ContractVersion)
        .filter_by(contract_id=contract_id)
        .order_by(ContractVersion.version_no.desc())
        .first()
    )
    return normalize_currency(latest.currency if latest else DEFAULT_CURRENCY)


@router.get("/sites")
def sites(user=Depends(get_current_user), db: Session = Depends(get_db)):
    grants = memberships_of(user)
    return [
        fields(s, "id", "org_id", "name")
        for s in db.query(Site).order_by(Site.name).all()
        if any(
            m["org_id"] == s.org_id
            and (m.get("site_id") is None or m["site_id"] == s.id)
            and m["role"] != "partner_readonly"
            for m in grants
        )
    ]


@router.get("/contractors")
def contractors(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    return [
        fields(c, "id", "name")
        for c in db.query(Contractor).filter_by(org_id=org_id).limit(200)
    ]


@router.get("/contracts")
def contracts(
    org_id: str,
    site_id: str,
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    out = []
    for c in (
        db.query(Contract)
        .filter_by(org_id=org_id, site_id=site_id)
        .order_by(Contract.created_at.desc(), Contract.id)
        .offset(offset)
        .limit(limit)
    ):
        cv = (
            db.query(ContractVersion)
            .filter_by(contract_id=c.id)
            .order_by(ContractVersion.version_no.desc())
            .first()
        )
        rate = (
            db.query(RateLine).filter_by(contract_version_id=cv.id).first()
            if cv
            else None
        )
        out.append(
            {
                **fields(c, "id", "title", "contractor_id"),
                "status": cv.status if cv else "draft",
                "lifecycle_status": (
                    "active"
                    if cv
                    and cv.status == "approved"
                    and getattr(cv, "lifecycle_status", None)
                    in (None, "draft", "approved")
                    else getattr(cv, "lifecycle_status", None) or "draft"
                ),
                "version_id": cv.id if cv else None,
                "version_no": cv.version_no if cv else 0,
                "rate": str(rate.rate) if rate else None,
                "work_code": rate.work_code if rate else None,
                "effective_from": cv.effective_from.isoformat() if cv else None,
                "created_by": cv.created_by if cv else None,
            }
        )
    return out


@router.post("/contracts")
def create_contract(
    body: ContractIn,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, body.org_id, body.site_id, "contract_preparer", "tenant_admin")
    payload_hash = request_payload_hash(body.model_dump(mode="json"))
    cached = lookup_idempotency(
        db,
        org_id=body.org_id,
        actor_id=user.id,
        method="POST",
        path="/contracts",
        key=idempotency_key,
        payload_hash=payload_hash,
    )
    if cached is not None:
        return cached
    supplier = db.get(Contractor, body.contractor_id)
    if not supplier or supplier.org_id != body.org_id:
        raise HTTPException(404, "Contractor not found")
    if body.effective_to and utc(body.effective_to) < utc(body.effective_from):
        raise HTTPException(422, "Invalid effective date range")
    require_supported_unit(body.unit)
    _validate_pricing(body)
    try:
        currency = normalize_currency(body.currency)
    except CurrencyError as exc:
        raise HTTPException(422, str(exc)) from exc
    contract = Contract(
        org_id=body.org_id,
        site_id=body.site_id,
        contractor_id=body.contractor_id,
        title=body.title,
    )
    db.add(contract)
    db.flush()
    cv = ContractVersion(
        contract_id=contract.id,
        version_no=1,
        created_by=user.id,
        effective_from=utc(body.effective_from),
        effective_to=utc(body.effective_to),
        currency=currency,
        status="draft",
        lifecycle_status="draft",
        tax_treatment=body.tax_treatment,
        tax_rate_percent=body.tax_rate_percent,
    )
    db.add(cv)
    db.flush()
    db.add(
        RateLine(
            contract_version_id=cv.id,
            work_code=body.work_code,
            unit=body.unit,
            rate=body.rate,
            cap_hours=body.cap_hours,
            minimum_hours=body.minimum_hours,
            minimum_explicit=body.minimum_explicit,
            standby_rate=body.standby_rate,
            standby_explicit=body.standby_explicit,
        )
    )
    audit(db, user, contract, "contract.drafted", body.model_dump())
    response = {
        "id": contract.id,
        "version_id": cv.id,
        "status": cv.status,
        "lifecycle_status": cv.lifecycle_status,
    }
    store_idempotency(
        db,
        org_id=body.org_id,
        site_id=body.site_id,
        actor_id=user.id,
        method="POST",
        path="/contracts",
        key=idempotency_key,
        payload_hash=payload_hash,
        response=response,
        entity_type="contracts",
        entity_id=contract.id,
    )
    enqueue_outbox(
        db,
        org_id=body.org_id,
        site_id=body.site_id,
        event_type="contract.drafted",
        entity_type="contracts",
        entity_id=contract.id,
        payload=response,
    )
    replay = commit_idempotent(
        db,
        org_id=body.org_id,
        actor_id=user.id,
        method="POST",
        path="/contracts",
        key=idempotency_key,
        payload_hash=payload_hash,
    )
    return replay if replay is not None else response


@router.post("/contracts/{contract_id}/approve")
def approve_contract(
    contract_id: str,
    version_id: str | None = None,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    contract = entity_scope(
        db, user, db.get(Contract, contract_id), "contract_approver"
    )
    payload_hash = request_payload_hash(
        {"contract_id": contract_id, "version_id": version_id}
    )
    cached = lookup_idempotency(
        db,
        org_id=contract.org_id,
        actor_id=user.id,
        method="POST",
        path=f"/contracts/{contract_id}/approve",
        key=idempotency_key,
        payload_hash=payload_hash,
    )
    if cached is not None:
        return cached
    db.query(Contract).filter_by(id=contract.id).with_for_update().one()
    cv = (
        db.query(ContractVersion)
        .filter_by(contract_id=contract.id)
        .order_by(ContractVersion.version_no.desc())
        .with_for_update()
        .first()
    )
    if not cv or (version_id is not None and cv.id != version_id):
        raise HTTPException(409, "Contract version changed; refresh before approval")
    if cv.status != "draft":
        raise HTTPException(409, "Only a draft version can be approved")
    edited_version = any(
        json.loads(event.new_value or "{}").get("version_id") == cv.id
        for event in db.query(AuditEvent).filter_by(
            entity_id=contract.id, actor_id=user.id, action="contract.draft_updated"
        )
    )
    if cv.created_by == user.id or edited_version:
        raise HTTPException(403, "Contract preparer cannot approve their own version")
    rates = db.query(RateLine).filter_by(contract_version_id=cv.id).all()
    snapshot = {
        "effective_from": str(cv.effective_from),
        "effective_to": str(cv.effective_to),
        "currency": cv.currency,
        "lifecycle_status": "active",
        "tax_treatment": cv.tax_treatment,
        "tax_rate_percent": str(cv.tax_rate_percent),
        "rates": [
            fields(
                r,
                "work_code",
                "unit",
                "rate",
                "cap_hours",
                "minimum_hours",
                "minimum_explicit",
                "standby_rate",
                "standby_explicit",
            )
            for r in rates
        ],
    }
    cv.content_hash = hashlib.sha256(
        json.dumps(snapshot, sort_keys=True).encode()
    ).hexdigest()
    cv.status, cv.approved_by, cv.approved_at = "approved", user.id, datetime.now(UTC)
    cv.lifecycle_status = "active"
    contract.revision += 1
    audit(
        db,
        user,
        contract,
        "contract.approved",
        {"version_id": cv.id, "content_hash": cv.content_hash},
    )
    response = {
        "id": contract.id,
        "version_id": cv.id,
        "status": cv.status,
        "lifecycle_status": cv.lifecycle_status,
    }
    store_idempotency(
        db,
        org_id=contract.org_id,
        site_id=contract.site_id,
        actor_id=user.id,
        method="POST",
        path=f"/contracts/{contract_id}/approve",
        key=idempotency_key,
        payload_hash=payload_hash,
        response=response,
        entity_type="contracts",
        entity_id=contract.id,
    )
    enqueue_outbox(
        db,
        org_id=contract.org_id,
        site_id=contract.site_id,
        event_type="contract.approved",
        entity_type="contracts",
        entity_id=contract.id,
        payload=response,
    )
    replay = commit_idempotent(
        db,
        org_id=contract.org_id,
        actor_id=user.id,
        method="POST",
        path=f"/contracts/{contract_id}/approve",
        key=idempotency_key,
        payload_hash=payload_hash,
    )
    return replay if replay is not None else response


@router.get("/contracts/{contract_id}/versions")
def contract_versions(
    contract_id: str, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    contract = entity_scope(db, user, db.get(Contract, contract_id))
    return [
        {
            **fields(
                v,
                "id",
                "version_no",
                "status",
                "lifecycle_status",
                "tax_treatment",
                "tax_rate_percent",
                "effective_from",
                "effective_to",
                "created_by",
                "approved_by",
                "approved_at",
                "content_hash",
            ),
            "rates": [
                fields(
                    r,
                    "work_code",
                    "unit",
                    "rate",
                    "cap_hours",
                    "minimum_hours",
                    "minimum_explicit",
                    "standby_rate",
                    "standby_explicit",
                )
                for r in db.query(RateLine).filter_by(contract_version_id=v.id)
            ],
        }
        for v in db.query(ContractVersion)
        .filter_by(contract_id=contract.id)
        .order_by(ContractVersion.version_no.desc())
    ]


@router.post("/contracts/{contract_id}/versions")
def create_contract_version(
    contract_id: str,
    body: VersionIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    contract = entity_scope(
        db, user, db.get(Contract, contract_id), "contract_preparer", "tenant_admin"
    )
    db.query(Contract).filter_by(id=contract.id).with_for_update().one()
    latest = (
        db.query(ContractVersion)
        .filter_by(contract_id=contract.id)
        .order_by(ContractVersion.version_no.desc())
        .first()
    )
    if latest and latest.status == "draft":
        raise HTTPException(
            409, "Approve the existing draft before creating a revision"
        )
    if body.effective_to and utc(body.effective_to) < utc(body.effective_from):
        raise HTTPException(422, "Invalid effective date range")
    require_supported_unit(body.unit)
    _validate_pricing(body)
    if latest and utc(body.effective_from) <= utc(latest.effective_from):
        raise HTTPException(422, "A revision must begin after the previous version")
    cv = ContractVersion(
        contract_id=contract.id,
        version_no=(latest.version_no + 1 if latest else 1),
        created_by=user.id,
        effective_from=utc(body.effective_from),
        effective_to=utc(body.effective_to),
        # A revision keeps the contract currency. Changing currency is a
        # new contract, not a version of this one.
        currency=latest.currency if latest else DEFAULT_CURRENCY,
        status="draft",
        lifecycle_status="draft",
        tax_treatment=body.tax_treatment,
        tax_rate_percent=body.tax_rate_percent,
    )
    db.add(cv)
    db.flush()
    db.add(
        RateLine(
            contract_version_id=cv.id,
            work_code=body.work_code,
            unit=body.unit,
            rate=body.rate,
            cap_hours=body.cap_hours,
            minimum_hours=body.minimum_hours,
            minimum_explicit=body.minimum_explicit,
            standby_rate=body.standby_rate,
            standby_explicit=body.standby_explicit,
        )
    )
    audit(
        db,
        user,
        contract,
        "contract.version_drafted",
        {"version_id": cv.id, **body.model_dump()},
    )
    contract.revision += 1
    db.commit()
    return {"id": cv.id, "version_no": cv.version_no, "status": cv.status}


LIFECYCLE_TRANSITIONS = {
    "draft": {"under_review"},
    "under_review": {"draft"},
    "active": {"suspended", "expired", "archived"},
    "suspended": {"active", "expired", "archived"},
    "expired": {"archived"},
    "archived": set(),
}


@router.post("/contracts/{contract_id}/versions/{version_id}/lifecycle")
def transition_contract_lifecycle(
    contract_id: str,
    version_id: str,
    body: LifecycleIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    contract = db.get(Contract, contract_id)
    if contract is None:
        raise HTTPException(404, "Contract not found")
    if body.status in ("under_review", "draft"):
        roles = ("contract_preparer", "contract_approver", "tenant_admin")
    else:
        roles = ("contract_approver", "tenant_admin")
    entity_scope(db, user, contract, *roles)
    db.query(Contract).filter_by(id=contract.id).with_for_update().one()
    cv = (
        db.query(ContractVersion)
        .filter_by(id=version_id, contract_id=contract.id)
        .with_for_update()
        .first()
    )
    if cv is None:
        raise HTTPException(404, "Contract version not found")
    stored_lifecycle = getattr(cv, "lifecycle_status", None)
    current = (
        "active"
        if cv.status == "approved" and stored_lifecycle in (None, "draft", "approved")
        else stored_lifecycle or "draft"
    )
    if body.expected_lifecycle_status != current:
        raise HTTPException(409, "Stale lifecycle status; refresh before deciding")
    if body.status not in LIFECYCLE_TRANSITIONS.get(current, set()):
        raise HTTPException(
            409, f"Cannot move a contract version from {current} to {body.status}"
        )
    if body.status == "active" and cv.created_by == user.id:
        raise HTTPException(
            403, "The version creator cannot activate their own version"
        )
    cv.lifecycle_status = body.status
    if body.status == "active":
        cv.status = "approved"
    contract.revision += 1
    audit(
        db,
        user,
        contract,
        "contract.lifecycle_changed",
        {
            "version_id": cv.id,
            "from_lifecycle_status": current,
            "lifecycle_status": body.status,
        },
    )
    db.commit()
    return {
        "id": contract.id,
        "version_id": cv.id,
        "status": cv.status,
        "lifecycle_status": cv.lifecycle_status,
    }


def add_evidence(db, user, body):
    c = contract_for(
        db,
        user,
        body.contract_id,
        body.org_id,
        body.site_id,
        "operations_verifier",
        "tenant_admin",
    )
    require_supported_unit(body.unit)
    if body.source_type not in (
        "contractor_reported",
        "system_derived",
        "estimated",
        "disputed",
    ):
        raise HTTPException(422, "Unsupported evidence source type")
    require_supported_evidence_category(body.evidence_category)
    if (body.gps_latitude is None) != (body.gps_longitude is None):
        raise HTTPException(422, "GPS latitude and longitude must be supplied together")
    package = None
    if body.work_package_id:
        package = db.get(WorkPackage, body.work_package_id)
        if (
            package is None
            or package.org_id != body.org_id
            or package.site_id != body.site_id
            or package.contract_id != c.id
        ):
            raise HTTPException(404, "Work package not found for this contract")
        if package.status == "cancelled":
            raise HTTPException(422, "A cancelled work package cannot receive evidence")
        if package.unit != body.unit:
            raise HTTPException(422, "Evidence unit must match the work package unit")
    work = WorkRecord(
        org_id=body.org_id,
        site_id=body.site_id,
        contract_id=c.id,
        contractor_id=c.contractor_id,
        work_code=body.work_code,
        work_reference=body.work_reference,
        quantity=body.quantity,
        unit=body.unit,
        service_date=utc(body.service_date),
        status="imported",
        created_by=user.id,
        work_package_id=package.id if package else None,
        location_ref=body.location_ref,
        equipment_ref=body.equipment_ref,
        operator_ref=body.operator_ref,
        notes=body.notes,
        source_type=body.source_type,
        evidence_category=body.evidence_category,
        source_system=body.source_system,
        source_record_id=body.source_record_id or body.work_reference,
        gps_latitude=body.gps_latitude,
        gps_longitude=body.gps_longitude,
        drillhole_id=body.drillhole_id,
        programme_id=body.programme_id,
        evidence_expires_at=utc(body.evidence_expires_at)
        if body.evidence_expires_at
        else None,
    )
    db.add(work)
    db.flush()
    audit(db, user, work, "evidence.registered", body.model_dump())
    return work


@router.post("/evidence")
def create_evidence(
    body: EvidenceIn,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, body.org_id, body.site_id, "operations_verifier", "tenant_admin")
    payload_hash = request_payload_hash(body.model_dump(mode="json"))
    cached = lookup_idempotency(
        db,
        org_id=body.org_id,
        actor_id=user.id,
        method="POST",
        path="/evidence",
        key=idempotency_key,
        payload_hash=payload_hash,
    )
    if cached is not None:
        return cached
    work = add_evidence(db, user, body)
    response = fields(work, "id", "status", "work_reference", "quantity")
    store_idempotency(
        db,
        org_id=body.org_id,
        site_id=body.site_id,
        actor_id=user.id,
        method="POST",
        path="/evidence",
        key=idempotency_key,
        payload_hash=payload_hash,
        response=response,
        entity_type="work_records",
        entity_id=work.id,
    )
    enqueue_outbox(
        db,
        org_id=body.org_id,
        site_id=body.site_id,
        event_type="evidence.registered",
        entity_type="work_records",
        entity_id=work.id,
        payload=response,
    )
    replay = commit_idempotent(
        db,
        org_id=body.org_id,
        actor_id=user.id,
        method="POST",
        path="/evidence",
        key=idempotency_key,
        payload_hash=payload_hash,
    )
    return replay if replay is not None else response


@router.get("/evidence")
def evidence(
    org_id: str,
    site_id: str,
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    rows = (
        db.query(WorkRecord)
        .filter_by(org_id=org_id, site_id=site_id)
        .order_by(WorkRecord.created_at.desc(), WorkRecord.id)
        .offset(offset)
        .limit(limit)
        .all()
    )
    out = []
    for w in rows:
        quality = (
            "independently_attested"
            if w.status == "attested"
            else "disputed"
            if w.status == "rejected"
            else (w.source_type or "contractor_reported")
        )
        out.append(
            {
                **fields(
                    w,
                    "id",
                    "work_reference",
                    "work_code",
                    "quantity",
                    "unit",
                    "service_date",
                    "status",
                    "attested_by",
                    "contract_id",
                    "work_package_id",
                    "location_ref",
                    "equipment_ref",
                    "operator_ref",
                    "notes",
                    "source_type",
                    "evidence_category",
                    "source_system",
                    "source_record_id",
                    "gps_latitude",
                    "gps_longitude",
                ),
                "evidence_quality": quality,
            }
        )
    return out


@router.post("/evidence/{work_id}/attest")
def attest(
    work_id: str,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    work = entity_scope(
        db,
        user,
        db.query(WorkRecord).filter_by(id=work_id).with_for_update().first(),
        "operations_verifier",
    )
    payload_hash = request_payload_hash({"work_id": work_id})
    cached = lookup_idempotency(
        db,
        org_id=work.org_id,
        actor_id=user.id,
        method="POST",
        path=f"/evidence/{work_id}/attest",
        key=idempotency_key,
        payload_hash=payload_hash,
    )
    if cached is not None:
        return cached
    if work.status != "imported":
        raise HTTPException(409, "Only imported records may be attested")
    if (
        work.created_by == user.id
        or db.query(AuditEvent)
        .filter_by(entity_id=work.id, actor_id=user.id, action="evidence.updated")
        .first()
    ):
        raise HTTPException(
            403, "An independent operations verifier must attest this record"
        )
    work.status, work.attested_by, work.attested_at = (
        "attested",
        user.id,
        datetime.now(UTC),
    )
    work.revision += 1
    audit(
        db,
        user,
        work,
        "evidence.attested",
        {"quantity": str(work.quantity), "source_actor": work.created_by},
    )
    response = fields(work, "id", "status", "attested_by")
    store_idempotency(
        db,
        org_id=work.org_id,
        site_id=work.site_id,
        actor_id=user.id,
        method="POST",
        path=f"/evidence/{work_id}/attest",
        key=idempotency_key,
        payload_hash=payload_hash,
        response=response,
        entity_type="work_records",
        entity_id=work.id,
    )
    enqueue_outbox(
        db,
        org_id=work.org_id,
        site_id=work.site_id,
        event_type="evidence.attested",
        entity_type="work_records",
        entity_id=work.id,
        payload=response,
    )
    replay = commit_idempotent(
        db,
        org_id=work.org_id,
        actor_id=user.id,
        method="POST",
        path=f"/evidence/{work_id}/attest",
        key=idempotency_key,
        payload_hash=payload_hash,
    )
    return replay if replay is not None else response


def add_invoice(db, user, body):
    c = contract_for(
        db,
        user,
        body.contract_id,
        body.org_id,
        body.site_id,
        "ap_analyst",
        "tenant_admin",
    )
    if (
        db.query(Invoice)
        .filter_by(
            org_id=body.org_id,
            contractor_id=c.contractor_id,
            supplier_invoice_no=body.supplier_invoice_no,
        )
        .first()
    ):
        raise HTTPException(
            409,
            "Duplicate supplier invoice reference; investigate the existing invoice",
        )
    try:
        currency = contract_currency(db, c.id)
    except CurrencyError as exc:
        raise HTTPException(422, str(exc)) from exc
    invoice = Invoice(
        org_id=body.org_id,
        site_id=body.site_id,
        contract_id=c.id,
        contractor_id=c.contractor_id,
        supplier_invoice_no=body.supplier_invoice_no,
        currency=currency,
        created_by=user.id,
    )
    db.add(invoice)
    db.flush()
    overrides = {
        row.work_code: row.description
        for row in db.query(WorkTypeConfig)
        .filter_by(org_id=body.org_id)
        .filter(
            (WorkTypeConfig.site_id == body.site_id)
            | (WorkTypeConfig.site_id.is_(None))
        )
        .all()
    }
    for n, line in enumerate(body.lines, 1):
        require_supported_unit(line.unit)
        resolved_description = resolve_line_description(
            line.description,
            work_code=line.work_code,
            unit=line.unit,
            contract_title=c.title,
            overrides=overrides,
        )
        db.add(
            InvoiceLine(
                invoice_id=invoice.id,
                line_no=n,
                work_code=line.work_code,
                quantity=line.quantity,
                unit=line.unit,
                unit_price=line.unit_price,
                amount=(line.quantity * line.unit_price).quantize(
                    amount_quantum(currency), rounding=ROUND_HALF_UP
                ),
                service_date=utc(line.service_date),
                work_reference=line.work_reference,
                description=resolved_description,
                drillhole_id=line.drillhole_id,
                programme_id=line.programme_id,
                external_record_id=line.external_record_id,
            )
        )
    invoice.fingerprint = hashlib.sha256(
        json.dumps(body.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()
    audit(
        db,
        user,
        invoice,
        "invoice.registered",
        {
            "supplier_invoice_no": invoice.supplier_invoice_no,
            "lines": len(body.lines),
            "fingerprint": invoice.fingerprint,
        },
    )
    return invoice


@router.post("/invoices")
def create_invoice(
    body: InvoiceIn,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, body.org_id, body.site_id, "ap_analyst", "tenant_admin")
    payload_hash = request_payload_hash(body.model_dump(mode="json"))
    cached = lookup_idempotency(
        db,
        org_id=body.org_id,
        actor_id=user.id,
        method="POST",
        path="/invoices",
        key=idempotency_key,
        payload_hash=payload_hash,
    )
    if cached is not None:
        return cached
    invoice = add_invoice(db, user, body)
    response = {
        "id": invoice.id,
        "supplier_invoice_no": invoice.supplier_invoice_no,
        "status": invoice.status,
    }
    store_idempotency(
        db,
        org_id=body.org_id,
        site_id=body.site_id,
        actor_id=user.id,
        method="POST",
        path="/invoices",
        key=idempotency_key,
        payload_hash=payload_hash,
        response=response,
        entity_type="invoices",
        entity_id=invoice.id,
    )
    enqueue_outbox(
        db,
        org_id=body.org_id,
        site_id=body.site_id,
        event_type="invoice.registered",
        entity_type="invoices",
        entity_id=invoice.id,
        payload=response,
    )
    replay = commit_idempotent(
        db,
        org_id=body.org_id,
        actor_id=user.id,
        method="POST",
        path="/invoices",
        key=idempotency_key,
        payload_hash=payload_hash,
    )
    return replay if replay is not None else response


def invoice_row(db, invoice):
    supplier = db.get(Contractor, invoice.contractor_id)
    lines = db.query(InvoiceLine).filter_by(invoice_id=invoice.id).all()
    return {
        **fields(
            invoice,
            "id",
            "supplier_invoice_no",
            "status",
            "currency",
            "contract_id",
            "created_at",
        ),
        "contractor_name": supplier.name if supplier else "Unknown",
        "total": str(sum((line.amount for line in lines), Decimal(0))),
    }


@router.get("/invoices")
def invoices(
    org_id: str,
    site_id: str,
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    return [
        invoice_row(db, i)
        for i in db.query(Invoice)
        .filter_by(org_id=org_id, site_id=site_id)
        .order_by(Invoice.created_at.desc(), Invoice.id)
        .offset(offset)
        .limit(limit)
    ]


@router.get("/invoices/{invoice_id}")
def invoice_detail(
    invoice_id: str, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    invoice = entity_scope(db, user, db.get(Invoice, invoice_id))
    run = (
        db.query(ReconciliationRun)
        .filter_by(invoice_id=invoice.id, is_current=True)
        .first()
    )
    from app.routers.persistence import _run_out

    return {
        **invoice_row(db, invoice),
        "lines": [
            fields(
                line,
                "id",
                "line_no",
                "work_code",
                "description",
                "quantity",
                "unit",
                "unit_price",
                "amount",
                "work_reference",
                "service_date",
            )
            for line in db.query(InvoiceLine)
            .filter_by(invoice_id=invoice.id)
            .order_by(InvoiceLine.line_no)
        ],
        "current_run": _run_out(db, run) if run else None,
    }


@router.get("/admin/users")
def users(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(
        db,
        user,
        org_id,
        site_id,
        "tenant_admin",
        "contract_preparer",
        "contract_approver",
        "operations_verifier",
        "ap_analyst",
        "finance_approver",
        "auditor",
    )
    return [
        {
            "id": m.user_id,
            "membership_id": m.id,
            "email": db.get(User, m.user_id).email,
            "role": m.role,
            "roles": [m.role],
            "site_id": m.site_id,
        }
        for m in db.query(Membership).filter_by(org_id=org_id).all()
        if m.site_id in (site_id, None)
        or any(
            grant["org_id"] == org_id
            and grant.get("site_id") is None
            and grant["role"] == "tenant_admin"
            for grant in memberships_of(user)
        )
    ]
