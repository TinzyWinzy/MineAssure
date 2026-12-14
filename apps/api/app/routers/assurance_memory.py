"""Assurance rule hypothesis and outcome API.

Writing a hypothesis is a governance act and needs a tenant administrator.
Recording an outcome is an investigation act and is open to the roles that
investigate. Nothing here changes a confidence or a threshold.
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.models import (
    AssuranceHypothesis,
    AuditEvent,
    Finding,
    ReconciliationRun,
)
from app.routers.domain import StrictModel, Text
from app.services.access import fields, request_id_context, scope
from app.services.assurance_memory import (
    record_outcome,
    register_hypothesis,
    rule_health,
)

router = APIRouter(prefix="/assurance", tags=["assurance memory"])

INVESTIGATOR_ROLES = ("ap_analyst", "finance_approver", "auditor", "tenant_admin")


class HypothesisIn(StrictModel):
    org_id: Text
    site_id: Text
    rule_code: Text
    statement: Text
    baseline: dict = Field(default_factory=dict)
    confidence: Decimal | None = Field(default=None, ge=0, le=1)
    confidence_rationale: str | None = Field(default=None, max_length=2000)


class OutcomeIn(StrictModel):
    result: Literal["supported", "rejected", "inconclusive"]
    source: Literal["investigation", "corpus", "synthetic"] = "investigation"
    finding_id: str | None = None
    metrics: dict = Field(default_factory=dict)
    notes: str | None = Field(default=None, max_length=5000)


def _audit(db, user, hypothesis, action: str, details: dict) -> None:
    db.add(
        AuditEvent(
            org_id=hypothesis.org_id,
            site_id=hypothesis.site_id,
            actor_id=user.id,
            action=action,
            entity_type="assurance_hypotheses",
            entity_id=hypothesis.id,
            new_value=json.dumps(details, sort_keys=True, default=str),
            request_id=request_id_context.get(),
        )
    )


@router.post("/hypotheses")
def create_hypothesis(
    body: HypothesisIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, body.org_id, body.site_id, "tenant_admin")
    try:
        hypothesis = register_hypothesis(
            db,
            org_id=body.org_id,
            site_id=body.site_id,
            rule_code=body.rule_code,
            statement=body.statement,
            baseline=body.baseline,
            created_by=user.id,
            confidence=body.confidence,
            confidence_rationale=body.confidence_rationale,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    _audit(
        db,
        user,
        hypothesis,
        "assurance.hypothesis_registered",
        {"rule_code": hypothesis.rule_code, "version": hypothesis.version},
    )
    db.commit()
    return fields(
        hypothesis,
        "id",
        "org_id",
        "site_id",
        "rule_code",
        "statement",
        "baseline_json",
        "confidence",
        "confidence_rationale",
        "version",
        "created_at",
    )


@router.get("/hypotheses")
def hypotheses(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    rows = (
        db.query(AssuranceHypothesis)
        .filter_by(org_id=org_id, site_id=site_id)
        .order_by(AssuranceHypothesis.rule_code, AssuranceHypothesis.version.desc())
    )
    return [
        fields(
            row,
            "id",
            "rule_code",
            "statement",
            "baseline_json",
            "confidence",
            "version",
            "superseded_at",
            "created_at",
        )
        for row in rows
    ]


@router.post("/hypotheses/{hypothesis_id}/outcomes")
def create_outcome(
    hypothesis_id: str,
    body: OutcomeIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    hypothesis = db.get(AssuranceHypothesis, hypothesis_id)
    if hypothesis is None:
        raise HTTPException(404, "Hypothesis not found")
    scope(db, user, hypothesis.org_id, hypothesis.site_id, *INVESTIGATOR_ROLES)
    if body.finding_id:
        finding = db.get(Finding, body.finding_id)
        run = db.get(ReconciliationRun, finding.run_id) if finding else None
        if (
            finding is None
            or run is None
            or run.org_id != hypothesis.org_id
            or run.site_id != hypothesis.site_id
        ):
            raise HTTPException(404, "Finding not found for this tenant and site")
        if finding.rule_code != hypothesis.rule_code:
            raise HTTPException(422, "Finding rule does not match the hypothesis")
    try:
        outcome = record_outcome(
            db,
            hypothesis=hypothesis,
            result=body.result,
            source=body.source,
            recorded_by=user.id,
            finding_id=body.finding_id,
            metrics=body.metrics,
            notes=body.notes,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    _audit(
        db,
        user,
        hypothesis,
        "assurance.outcome_recorded",
        {"result": outcome.result, "source": outcome.source},
    )
    db.commit()
    return fields(
        outcome,
        "id",
        "hypothesis_id",
        "finding_id",
        "source",
        "result",
        "metrics_json",
        "notes",
        "recorded_by",
        "recorded_at",
    )


@router.get("/rule-health")
def health(
    org_id: str,
    site_id: str,
    min_sample: int = Query(20, ge=1, le=10000),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    return rule_health(db, org_id, site_id, min_sample)
