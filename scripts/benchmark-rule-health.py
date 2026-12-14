"""Benchmark the rule outcome ledger before and after it exists.

The same script runs on both sides of the change.

Before, it measures what is knowable today. Findings per rule from the
database, and no outcome ledger at all, so rule health cannot be computed.

After, it opens one transaction, seeds hypotheses and a bounded number of
outcomes, renders the rule health report, times it, and rolls everything
back. Nothing is persisted.

Run from the repository root with the API virtual environment and
DATABASE_URL set.
"""

import json
import statistics
import sys
import time
from pathlib import Path

from sqlalchemy import inspect, text

project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root / "apps" / "api"))

from app.db import engine  # noqa: E402

RULES = ("R001", "R002", "R003", "R004", "R006", "R007", "R008")
OUTCOMES = 5000


def findings_by_rule() -> dict:
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT rule_code, count(*) FROM findings GROUP BY rule_code")
        ).all()
    return {code: count for code, count in rows}


def before() -> dict:
    start = time.perf_counter()
    counts = findings_by_rule()
    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
    return {
        "mode": "before",
        "findings_by_rule": counts,
        "manual_aggregation_ms": elapsed_ms,
        "outcome_ledger": "absent",
        "outcome_coverage_rules": 0,
        "rule_health_report_ms": None,
        "note": "Rule health cannot be computed. Only finding counts exist.",
    }


def after() -> dict:
    from app.models import AssuranceHypothesis, AssuranceOutcome  # noqa: F401
    from app.services.assurance_memory import rule_health
    from app.db import SessionLocal
    from app.models import Organisation

    session = SessionLocal()
    try:
        row = session.execute(
            text("SELECT org_id, id FROM sites LIMIT 1")
        ).first()
        org, site = row[0], row[1]
        counts = findings_by_rule()
        baseline = {
            "corpus_scenarios": 88,
            "precision": 1.0,
            "recall": 1.0,
            "source": "docs/research/poc-corpus-report.json",
        }
        hypotheses = []
        for code in RULES:
            hypothesis = AssuranceHypothesis(
                org_id=org,
                site_id=site,
                rule_code=code,
                statement=f"{code} detects its declared discrepancy class without false positives",
                baseline_json=json.dumps(baseline, sort_keys=True),
                confidence=None,
                confidence_rationale="Seeded from the synthetic corpus, not a measured customer result",
                version=1,
                created_by="benchmark",
            )
            session.add(hypothesis)
            session.flush()
            hypotheses.append(hypothesis)
        for index in range(OUTCOMES):
            hypothesis = hypotheses[index % len(hypotheses)]
            session.add(
                AssuranceOutcome(
                    org_id=org,
                    site_id=site,
                    hypothesis_id=hypothesis.id,
                    source="synthetic",
                    result=("supported", "rejected", "inconclusive")[index % 3],
                    metrics_json=json.dumps({"amount": str(index)}),
                    notes="benchmark row",
                    recorded_by="benchmark",
                )
            )
        session.flush()

        timings = []
        report = None
        for _ in range(3):
            start = time.perf_counter()
            report = rule_health(session, org, site)
            timings.append((time.perf_counter() - start) * 1000)
        covered = sum(1 for row in report["rules"] if row["outcomes"]["total"] > 0)
        return {
            "mode": "after",
            "findings_by_rule": counts,
            "seeded_outcomes": OUTCOMES,
            "seeded_hypotheses": len(hypotheses),
            "outcome_coverage_rules": f"{covered}/{len(RULES)}",
            "rule_health_report_ms_median": round(statistics.median(timings), 2),
            "rule_health_report_ms_runs": [round(value, 2) for value in timings],
            "sample_recommendation": report["rules"][0]["recommendation"],
            "note": "Seeded inside a transaction that is rolled back.",
        }
    finally:
        session.rollback()
        session.close()


def main() -> None:
    tables = set(inspect(engine).get_table_names())
    result = after() if "assurance_outcomes" in tables else before()
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
