"""Rule hypothesis and outcome memory through the real API."""

from sqlalchemy import text

from app.models import AssuranceHypothesis


def register(client, pilot, rule="R001", baseline=None, role="tenant_admin"):
    return client.post(
        "/api/v1/assurance/hypotheses",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "rule_code": rule,
            "statement": f"{rule} detects its declared class",
            "baseline": baseline or {"precision": 0.9, "source": "corpus"},
            "confidence": "0.6",
            "confidence_rationale": "Synthetic baseline, not a customer result",
        },
        headers=pilot["headers"](role),
    )


def record(client, pilot, hypothesis_id, result, role="ap_analyst"):
    response = client.post(
        f"/api/v1/assurance/hypotheses/{hypothesis_id}/outcomes",
        json={"result": result, "source": "investigation"},
        headers=pilot["headers"](role),
    )
    return response


def health(client, pilot, min_sample=None):
    params = {"org_id": pilot["org"], "site_id": pilot["site"]}
    if min_sample is not None:
        params["min_sample"] = min_sample
    response = client.get(
        "/api/v1/assurance/rule-health",
        params=params,
        headers=pilot["headers"]("auditor"),
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_hypothesis_registration_requires_admin(client, pilot):
    assert register(client, pilot, role="ap_analyst").status_code == 403
    created = register(client, pilot)
    assert created.status_code == 200, created.text
    assert created.json()["version"] == 1


def test_outcomes_aggregate_and_confidence_is_never_updated(client, db, pilot):
    hypothesis = register(client, pilot).json()
    for _ in range(3):
        assert record(client, pilot, hypothesis["id"], "supported").status_code == 200
    assert record(client, pilot, hypothesis["id"], "rejected").status_code == 200

    rule = health(client, pilot)["rules"][0]
    assert rule["outcomes"] == {
        "supported": 3,
        "rejected": 1,
        "inconclusive": 0,
        "total": 4,
    }
    assert rule["recommendation"] == "insufficient evidence"
    assert health(client, pilot)["confidence_policy"] == "never updated automatically"
    stored = db.get(AssuranceHypothesis, hypothesis["id"])
    assert str(stored.confidence) == "0.6000"


def test_recommendation_changes_with_evidence_but_not_confidence(client, db, pilot):
    hypothesis = register(client, pilot, baseline={"precision": 0.9}).json()
    for _ in range(20):
        assert record(client, pilot, hypothesis["id"], "rejected").status_code == 200
    rule = health(client, pilot)["rules"][0]
    assert rule["recommendation"].startswith("review rule")
    assert rule["observed_supported_rate"] == 0
    assert str(db.get(AssuranceHypothesis, hypothesis["id"]).confidence) == "0.6000"


def test_new_version_supersedes_and_health_reads_the_latest(client, db, pilot):
    first = register(client, pilot).json()
    second = register(client, pilot).json()
    assert second["version"] == 2
    assert db.get(AssuranceHypothesis, first["id"]).superseded_at is not None
    report = health(client, pilot)
    assert len(report["rules"]) == 1
    assert report["rules"][0]["hypothesis_id"] == second["id"]


def test_cross_tenant_access_is_denied(client, db, pilot):
    hypothesis = register(client, pilot).json()
    assert (
        record(
            client, pilot, hypothesis["id"], "supported", role="outsider"
        ).status_code
        == 403
    )
    denied = client.get(
        "/api/v1/assurance/hypotheses",
        params={"org_id": pilot["org"], "site_id": pilot["site"]},
        headers=pilot["headers"]("outsider"),
    )
    assert denied.status_code == 403


def test_invalid_outcome_values_are_rejected(client, pilot):
    hypothesis = register(client, pilot).json()
    assert record(client, pilot, hypothesis["id"], "maybe").status_code == 422
    unknown = client.post(
        "/api/v1/assurance/hypotheses/does-not-exist/outcomes",
        json={"result": "supported"},
        headers=pilot["headers"]("ap_analyst"),
    )
    assert unknown.status_code == 404


def test_new_tables_carry_the_tenant_isolation_policy(db):
    rows = db.execute(
        text(
            "SELECT tablename FROM pg_policies WHERE policyname = 'tenant_isolation' "
            "AND tablename IN ('assurance_hypotheses', 'assurance_outcomes')"
        )
    ).all()
    assert len(rows) == 2
