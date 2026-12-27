"""Measurable work packages under contracts.

A work package carries planned quantity and a named verifier. It does not
price invoices. Attested quantity is reported from work records so planned
scope remaining can be reviewed without treating a plan as evidence.
"""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.models import Contract, Membership, WorkPackage, WorkRecord
from app.routers.domain import Scoped, StrictModel, Text
from app.services.access import audit, entity_scope, fields, scope
from app.units import require_supported_unit

router = APIRouter(tags=["work-packages"])

CREATE_ROLES = ("contract_preparer", "contract_approver", "tenant_admin")
UPDATE_ROLES = ("contract_preparer", "contract_approver", "tenant_admin")


class WorkPackageIn(Scoped):
    contract_id: Text
    code: Text
    name: Text
    description: str | None = Field(default=None, max_length=4000)
    unit: str = "hour"
    planned_quantity: Decimal = Field(
        gt=0,
        le=Decimal(1000000000),
        max_digits=18,
        decimal_places=6,
        allow_inf_nan=False,
    )
    planned_start_at: datetime | None = None
    planned_end_at: datetime | None = None
    required_evidence: str | None = Field(default=None, max_length=4000)
    verifier_user_id: Text | None = None


class WorkPackageUpdateIn(StrictModel):
    expected_revision: int = Field(ge=1)
    name: Text | None = None
    description: str | None = Field(default=None, max_length=4000)
    planned_quantity: Decimal | None = Field(
        default=None,
        gt=0,
        le=Decimal(1000000000),
        max_digits=18,
        decimal_places=6,
        allow_inf_nan=False,
    )
    planned_start_at: datetime | None = None
    planned_end_at: datetime | None = None
    required_evidence: str | None = Field(default=None, max_length=4000)
    verifier_user_id: Text | None = None
    status: Literal["planned", "active", "completed", "cancelled"] | None = None


def _verifier_checked(db: Session, user_id: str | None, org_id: str) -> None:
    if user_id is None:
        return
    member = db.query(Membership).filter_by(org_id=org_id, user_id=user_id).first()
    if member is None:
        raise HTTPException(422, "Verifier user is not a member of this organisation")


def _out(db: Session, row: WorkPackage) -> dict:
    attested = db.query(func.coalesce(func.sum(WorkRecord.quantity), 0)).filter_by(
        work_package_id=row.id, status="attested"
    ).scalar() or Decimal(0)
    recorded = db.query(func.coalesce(func.sum(WorkRecord.quantity), 0)).filter_by(
        work_package_id=row.id
    ).scalar() or Decimal(0)
    return {
        **fields(
            row,
            "id",
            "org_id",
            "site_id",
            "contract_id",
            "contractor_id",
            "code",
            "name",
            "description",
            "unit",
            "planned_quantity",
            "planned_start_at",
            "planned_end_at",
            "required_evidence",
            "verifier_user_id",
            "status",
            "revision",
            "created_by",
            "created_at",
            "updated_at",
        ),
        "attested_quantity": str(attested),
        "recorded_quantity": str(recorded),
        "remaining_attested_quantity": str(row.planned_quantity - attested),
    }


def _date_range(start, end) -> None:
    if start and end and end < start:
        raise HTTPException(422, "Planned end date cannot be before planned start date")


@router.post("/work-packages")
def create_work_package(
    body: WorkPackageIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    scope(db, user, body.org_id, body.site_id, *CREATE_ROLES)
    require_supported_unit(body.unit)
    _date_range(body.planned_start_at, body.planned_end_at)
    _verifier_checked(db, body.verifier_user_id, body.org_id)
    contract = db.get(Contract, body.contract_id)
    if (
        contract is None
        or contract.org_id != body.org_id
        or contract.site_id != body.site_id
    ):
        raise HTTPException(404, "Contract not found")
    existing = (
        db.query(WorkPackage).filter_by(contract_id=contract.id, code=body.code).first()
    )
    if existing is not None:
        raise HTTPException(409, "Work package code already exists on this contract")
    row = WorkPackage(
        org_id=body.org_id,
        site_id=body.site_id,
        contract_id=contract.id,
        contractor_id=contract.contractor_id,
        code=body.code,
        name=body.name,
        description=body.description,
        unit=body.unit,
        planned_quantity=body.planned_quantity,
        planned_start_at=body.planned_start_at,
        planned_end_at=body.planned_end_at,
        required_evidence=body.required_evidence,
        verifier_user_id=body.verifier_user_id,
        status="planned",
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    audit(
        db,
        user,
        row,
        "work_package.created",
        {
            "contract_id": row.contract_id,
            "code": row.code,
            "planned_quantity": str(row.planned_quantity),
            "unit": row.unit,
        },
    )
    db.commit()
    return _out(db, row)


@router.get("/work-packages")
def work_packages(
    org_id: str,
    site_id: str,
    contract_id: str | None = None,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    query = db.query(WorkPackage).filter_by(org_id=org_id, site_id=site_id)
    if contract_id:
        query = query.filter_by(contract_id=contract_id)
    rows = (
        query.order_by(WorkPackage.created_at.desc(), WorkPackage.id).limit(200).all()
    )
    return [_out(db, row) for row in rows]


@router.get("/work-packages/{package_id}")
def work_package(
    package_id: str, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    row = db.get(WorkPackage, package_id)
    entity_scope(db, user, row)
    return _out(db, row)


@router.patch("/work-packages/{package_id}")
def update_work_package(
    package_id: str,
    body: WorkPackageUpdateIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.query(WorkPackage).filter_by(id=package_id).with_for_update().first()
    if row is None:
        raise HTTPException(404, "Work package not found")
    scope(db, user, row.org_id, row.site_id, *UPDATE_ROLES)
    if body.expected_revision != row.revision:
        raise HTTPException(409, "Stale work package revision; refresh before saving")
    _date_range(
        body.planned_start_at or row.planned_start_at,
        body.planned_end_at or row.planned_end_at,
    )
    if body.verifier_user_id is not None:
        _verifier_checked(db, body.verifier_user_id, row.org_id)
    if body.name is not None:
        row.name = body.name
    if body.description is not None:
        row.description = body.description
    if body.planned_quantity is not None:
        row.planned_quantity = body.planned_quantity
    if body.planned_start_at is not None:
        row.planned_start_at = body.planned_start_at
    if body.planned_end_at is not None:
        row.planned_end_at = body.planned_end_at
    if body.required_evidence is not None:
        row.required_evidence = body.required_evidence
    if body.verifier_user_id is not None:
        row.verifier_user_id = body.verifier_user_id
    if body.status is not None:
        row.status = body.status
    row.revision += 1
    audit(
        db,
        user,
        row,
        "work_package.updated",
        {
            "status": row.status,
            "planned_quantity": str(row.planned_quantity),
            "revision": row.revision,
        },
    )
    db.commit()
    return _out(db, row)
