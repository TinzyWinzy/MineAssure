"""Hypothesis and outcome memory for assurance rules.

The loop is register, record, advise. A hypothesis states what a rule
should achieve and against which baseline. Outcomes are evidence for or
against it, recorded as supported, rejected or inconclusive. The health
report compares observed support with the baseline and returns advice.

Two rules are absolute. Code never changes a stored confidence, and code
never changes a rule threshold. The recommendation is for a human to
accept or reject. This mirrors AEHML's discipline and ADR-004's rejection
of a scalar confidence score.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import AssuranceHypothesis, AssuranceOutcome

RESULTS = ("supported", "rejected", "inconclusive")
SOURCES = ("investigation", "corpus", "synthetic")
MIN_SAMPLE = 20
SUPPORT_MARGIN = 0.10


def latest_hypotheses(
    db: Session, org_id: str, site_id: str
) -> list[AssuranceHypothesis]:
    """The newest version of each rule's hypothesis, ordered by rule."""
    rows = (
        db.query(AssuranceHypothesis)
        .filter_by(org_id=org_id, site_id=site_id)
        .order_by(AssuranceHypothesis.rule_code, AssuranceHypothesis.version.desc())
        .all()
    )
    latest: dict[str, AssuranceHypothesis] = {}
    for row in rows:
        latest.setdefault(row.rule_code, row)
    return [latest[code] for code in sorted(latest)]


def register_hypothesis(
    db: Session,
    *,
    org_id: str,
    site_id: str,
    rule_code: str,
    statement: str,
    baseline: dict,
    created_by: str | None,
    confidence=None,
    confidence_rationale: str | None = None,
) -> AssuranceHypothesis:
    rule_code = (rule_code or "").strip().upper()
    if not rule_code:
        raise ValueError("rule_code is required")
    if not (statement or "").strip():
        raise ValueError("statement is required")
    current = (
        db.query(AssuranceHypothesis)
        .filter_by(org_id=org_id, site_id=site_id, rule_code=rule_code)
        .order_by(AssuranceHypothesis.version.desc())
        .first()
    )
    if current is not None and current.superseded_at is None:
        current.superseded_at = datetime.now(UTC)
    hypothesis = AssuranceHypothesis(
        org_id=org_id,
        site_id=site_id,
        rule_code=rule_code,
        statement=statement.strip(),
        baseline_json=json.dumps(baseline or {}, sort_keys=True),
        confidence=confidence,
        confidence_rationale=confidence_rationale,
        version=(current.version + 1) if current else 1,
        created_by=created_by,
    )
    db.add(hypothesis)
    db.flush()
    return hypothesis


def record_outcome(
    db: Session,
    *,
    hypothesis: AssuranceHypothesis,
    result: str,
    source: str,
    recorded_by: str | None,
    finding_id: str | None = None,
    metrics: dict | None = None,
    notes: str | None = None,
) -> AssuranceOutcome:
    if result not in RESULTS:
        raise ValueError(f"result must be one of {', '.join(RESULTS)}")
    if source not in SOURCES:
        raise ValueError(f"source must be one of {', '.join(SOURCES)}")
    outcome = AssuranceOutcome(
        org_id=hypothesis.org_id,
        site_id=hypothesis.site_id,
        hypothesis_id=hypothesis.id,
        finding_id=finding_id,
        source=source,
        result=result,
        metrics_json=json.dumps(metrics or {}, sort_keys=True),
        notes=notes,
        recorded_by=recorded_by,
    )
    db.add(outcome)
    db.flush()
    return outcome


def outcome_counts(db: Session, hypothesis_ids: list[str]) -> dict[str, dict[str, int]]:
    counts = {
        hypothesis_id: {result: 0 for result in RESULTS}
        for hypothesis_id in hypothesis_ids
    }
    if not hypothesis_ids:
        return counts
    rows = (
        db.query(
            AssuranceOutcome.hypothesis_id,
            AssuranceOutcome.result,
            func.count(),
        )
        .filter(AssuranceOutcome.hypothesis_id.in_(hypothesis_ids))
        .group_by(AssuranceOutcome.hypothesis_id, AssuranceOutcome.result)
        .all()
    )
    for hypothesis_id, result, count in rows:
        counts[hypothesis_id][result] = count
    return counts


def _recommendation(
    total: int, supported: int, baseline_precision: float | None, min_sample: int
) -> str:
    if total < min_sample:
        return "insufficient evidence"
    observed = supported / total
    if baseline_precision is None:
        return "review, no baseline precision is recorded"
    if observed < baseline_precision - SUPPORT_MARGIN:
        return "review rule, observed support is below baseline"
    if observed > baseline_precision + SUPPORT_MARGIN:
        return "review baseline, observed support is above it"
    return "hold, consistent with baseline"


def rule_health(
    db: Session, org_id: str, site_id: str, min_sample: int = MIN_SAMPLE
) -> dict:
    """Per-rule outcome summary and advice. Reads only, mutates nothing."""
    hypotheses = latest_hypotheses(db, org_id, site_id)
    counts = outcome_counts(db, [hypothesis.id for hypothesis in hypotheses])
    rules = []
    for hypothesis in hypotheses:
        tally = counts[hypothesis.id]
        total = sum(tally.values())
        supported = tally["supported"]
        baseline = json.loads(hypothesis.baseline_json or "{}")
        rules.append(
            {
                "rule_code": hypothesis.rule_code,
                "hypothesis_id": hypothesis.id,
                "version": hypothesis.version,
                "statement": hypothesis.statement,
                "baseline": baseline,
                "confidence": (
                    float(hypothesis.confidence)
                    if hypothesis.confidence is not None
                    else None
                ),
                "confidence_rationale": hypothesis.confidence_rationale,
                "outcomes": {**tally, "total": total},
                "observed_supported_rate": (
                    round(supported / total, 4) if total else None
                ),
                "sample_size": total,
                "recommendation": _recommendation(
                    total, supported, baseline.get("precision"), min_sample
                ),
            }
        )
    return {
        "org_id": org_id,
        "site_id": site_id,
        "min_sample": min_sample,
        "confidence_policy": "never updated automatically",
        "rules": rules,
    }
