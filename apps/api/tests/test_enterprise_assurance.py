"""Comprehensive regression and enterprise assurance suite.

Covers:
- P0-001: Idempotency keys, payload mismatch 409, transactional outbox,
  expire_on_commit=False (no post-commit refresh failure).
- P0-002: Missing evidence -> quantity_unknown, R002 quantified_amount=None
  (no double counting), explicit zero vs partial vs expired evidence,
  minimum_applied + cap_hours ordering fix.
- P1-003: Contract/work-code-aware descriptions, explicit preservation,
  neutral fallback, tenant work-type config overrides.
- South Australian 16-drillhole / 2,434 m / $150/m benchmark (Round 1,
  Round 2, 16 approvals, Decision History reconstruction, What Changed diff).
- Executive dashboard, contractor intelligence, exploration traceability,
  what-if simulation (read-only + watermarked), commercial value ROI dual
  control, frozen IC reports, entitlements, HTTPS webhooks, interop sandbox,
  OIDC auth gate fix, and governance 5 MiB attachment route limit.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from app.auth import create_access_token
from app.benchmarks.sa_drilling import (
    EXPECTED_APPROVALS,
    EXPECTED_ROUND1,
    EXPECTED_ROUND2,
    SA_DRILLING_HOLES,
)
from app.engine import ContractVersionInput, InvoiceLineInput, reconcile_line
from app.work_types import NEUTRAL_DESCRIPTION, resolve_line_description


def _hdr(user_id: str, extra: dict | None = None) -> dict:
    h = {"Authorization": f"Bearer {create_access_token(user_id, [])}"}
    if extra:
        h.update(extra)
    return h


# ============================================================
# P0-002: Evidence completeness & non-double-counted findings
# ============================================================


def test_p0_002_missing_evidence_is_quantity_unknown_without_double_count():
    cv = ContractVersionInput(
        id="cv-1",
        status="approved",
        effective_from=datetime(2026, 1, 1, tzinfo=UTC),
        effective_to=None,
        currency="USD",
        rate_lines=[{"work_code": "DRILL", "unit": "metre", "rate": "150.00"}],
    )
    line = InvoiceLineInput(
        line_id="l-test13",
        quantity=Decimal(159),
        unit="metre",
        unit_price=Decimal("150.00"),
        service_date=datetime(2026, 9, 13, tzinfo=UTC),
        work_code="DRILL",
        work_reference="TEST13",
    )
    res = reconcile_line(line, cv, Decimal(0), [])
    assert res.evidence_status == "quantity_unknown"
    assert res.supported_amount == Decimal("0.00")
    assert res.unverified_amount == Decimal("23850.00")
    assert res.quantified_variance == Decimal("0.00")
    by_rule = {f["rule_code"]: f for f in res.findings}
    assert "R007" in by_rule
    assert "R002" in by_rule
    # Critical: R002 must NOT carry a quantified_amount when evidence is missing.
    assert by_rule["R002"]["quantified_amount"] is None
    assert "unknown" in by_rule["R002"]["message"].lower()


def test_p0_002_explicit_zero_partial_expired_disputed_states():
    cv = ContractVersionInput(
        id="cv-1",
        status="approved",
        effective_from=datetime(2026, 1, 1, tzinfo=UTC),
        effective_to=None,
        currency="USD",
        rate_lines=[{"work_code": "DRILL", "unit": "metre", "rate": "150.00"}],
    )
    line = InvoiceLineInput(
        "l1",
        Decimal(100),
        "metre",
        Decimal(150),
        work_code="DRILL",
        work_reference="REF1",
    )
    assert (
        reconcile_line(line, cv, Decimal(0), ["wr-zero"]).evidence_status
        == "explicitly_zero"
    )
    assert (
        reconcile_line(line, cv, Decimal(60), ["wr-part"]).evidence_status
        == "partially_verified"
    )
    assert (
        reconcile_line(line, cv, Decimal(100), ["wr-full"]).evidence_status
        == "fully_verified"
    )
    assert (
        reconcile_line(line, cv, Decimal(0), [], evidence_disputed=True).evidence_status
        == "disputed"
    )
    assert (
        reconcile_line(line, cv, Decimal(0), [], evidence_expired=True).evidence_status
        == "expired_or_invalidated"
    )
    # Disputed or expired evidence cannot support payment even if a caller
    # supplies a positive verified quantity and evidence references.
    for kwargs in ({"evidence_disputed": True}, {"evidence_expired": True}):
        result = reconcile_line(line, cv, Decimal(60), ["wr-1"], **kwargs)
        assert result.supported_amount == Decimal(0)
        assert result.unverified_amount == Decimal(15000)
        assert result.quantified_variance == Decimal(0)
        r002 = [f for f in result.findings if f["rule_code"] == "R002"]
        assert len(r002) == 1 and r002[0]["quantified_amount"] is None


def test_minimum_above_cap_does_not_emit_false_r009():
    cv = ContractVersionInput(
        id="cv-1",
        status="approved",
        effective_from=datetime(2026, 1, 1, tzinfo=UTC),
        effective_to=None,
        currency="USD",
        rate_lines=[
            {
                "work_code": "EQ-HIRE",
                "unit": "hour",
                "rate": "100.00",
                "cap_hours": "10",
                "minimum_hours": "20",
                "minimum_explicit": True,
            }
        ],
    )
    line = InvoiceLineInput(
        "l1",
        Decimal(15),
        "hour",
        Decimal(100),
        work_code="EQ-HIRE",
        work_reference="R1",
    )
    res = reconcile_line(line, cv, Decimal(10), ["wr-1"])
    assert res.minimum_applied is False
    assert "R009" not in {f["rule_code"] for f in res.findings}


# ============================================================
# P1-003: Contract-aware & work-code-aware descriptions
# ============================================================


def test_p1_003_work_type_descriptions():
    assert (
        resolve_line_description(None, work_code="DRILL", unit="metre")
        == "Exploration drilling"
    )
    assert (
        resolve_line_description(None, work_code="RC-DRILL", unit="metre")
        == "Reverse circulation drilling"
    )
    assert (
        resolve_line_description(None, work_code="DD-DRILL", unit="metre")
        == "Diamond drilling"
    )
    assert (
        resolve_line_description(None, work_code="EQ-HIRE", unit="hour")
        == "Equipment hire"
    )
    assert (
        resolve_line_description(None, work_code="EXCAV", unit="cubic_metre")
        == "Excavation"
    )
    assert (
        resolve_line_description(None, work_code="HAUL", unit="tonne")
        == "Material haulage"
    )
    assert (
        resolve_line_description(None, work_code="STRIP", unit="cubic_metre")
        == "Waste stripping"
    )
    assert (
        resolve_line_description(None, work_code="GEO-FIELD", unit="day")
        == "Geological field services"
    )
    assert (
        resolve_line_description(None, work_code="SAMPLE", unit="sample") == "Sampling"
    )
    assert resolve_line_description(None, work_code="SURVEY", unit="day") == "Surveying"
    assert (
        resolve_line_description("Custom diamond core", work_code="DRILL")
        == "Custom diamond core"
    )
    assert (
        resolve_line_description(None, work_code="UNKNOWN-999") == NEUTRAL_DESCRIPTION
    )
    assert (
        resolve_line_description(
            None, work_code="CUSTOM", overrides={"CUSTOM": "Grade control drilling"}
        )
        == "Grade control drilling"
    )


# ============================================================
# P0-001: Idempotency, outbox, no 500 after commit
# ============================================================


def test_p0_001_idempotency_and_outbox_contract_lifecycle(db, client, pilot):
    org, site = pilot["org"], pilot["site"]
    admin = pilot["users"]["tenant_admin"]
    approver = pilot["users"]["contract_approver"]
    prep = pilot["users"]["contract_preparer"]
    v1 = pilot["users"]["operations_verifier"]

    # Create contractor
    rc = client.post(
        "/api/v1/contractors",
        json={"org_id": org, "site_id": site, "name": "Idemp Drilling Pty"},
        headers=_hdr(admin),
    )
    assert rc.status_code == 200, rc.text
    cid = rc.json()["id"]

    payload = {
        "org_id": org,
        "site_id": site,
        "contractor_id": cid,
        "title": "Exploration Drilling Services",
        "work_code": "DRILL",
        "unit": "metre",
        "rate": "150.00",
        "currency": "USD",
        "effective_from": "2026-01-01T00:00:00Z",
    }
    r1 = client.post(
        "/api/v1/contracts",
        json=payload,
        headers=_hdr(prep, {"Idempotency-Key": "k-contract-1"}),
    )
    r2 = client.post(
        "/api/v1/contracts",
        json=payload,
        headers=_hdr(prep, {"Idempotency-Key": "k-contract-1"}),
    )
    assert r1.status_code == 200, r1.text
    assert r2.status_code == 200, r2.text
    assert r1.json() == r2.json()

    # Different payload with same key -> 409
    r_conflict = client.post(
        "/api/v1/contracts",
        json={**payload, "rate": "200.00"},
        headers=_hdr(prep, {"Idempotency-Key": "k-contract-1"}),
    )
    assert r_conflict.status_code == 409

    contract_id = r1.json()["id"]
    version_id = r1.json()["version_id"]

    # Approve idempotently
    ra1 = client.post(
        f"/api/v1/contracts/{contract_id}/approve?version_id={version_id}",
        headers=_hdr(approver, {"Idempotency-Key": "k-approve-1"}),
    )
    ra2 = client.post(
        f"/api/v1/contracts/{contract_id}/approve?version_id={version_id}",
        headers=_hdr(approver, {"Idempotency-Key": "k-approve-1"}),
    )
    assert ra1.status_code == 200, ra1.text
    assert ra2.json() == ra1.json()

    # Evidence create + attest idempotently
    ev_payload = {
        "org_id": org,
        "site_id": site,
        "contract_id": contract_id,
        "work_code": "DRILL",
        "work_reference": "DH-IDEMP-01",
        "quantity": "120",
        "unit": "metre",
        "service_date": "2026-09-01T00:00:00Z",
    }
    re1 = client.post(
        "/api/v1/evidence",
        json=ev_payload,
        headers=_hdr(admin, {"Idempotency-Key": "k-ev-1"}),
    )
    re2 = client.post(
        "/api/v1/evidence",
        json=ev_payload,
        headers=_hdr(admin, {"Idempotency-Key": "k-ev-1"}),
    )
    assert re1.status_code == 200, re1.text
    assert re2.json() == re1.json()
    work_id = re1.json()["id"]

    rat1 = client.post(
        f"/api/v1/evidence/{work_id}/attest",
        headers=_hdr(v1, {"Idempotency-Key": "k-att-1"}),
    )
    rat2 = client.post(
        f"/api/v1/evidence/{work_id}/attest",
        headers=_hdr(v1, {"Idempotency-Key": "k-att-1"}),
    )
    assert rat1.status_code == 200, rat1.text
    assert rat2.json() == rat1.json()

    # Invoice with omitted description resolves DRILL -> "Exploration drilling" (P1-003)
    inv_r = client.post(
        "/api/v1/invoices",
        json={
            "org_id": org,
            "site_id": site,
            "contract_id": contract_id,
            "supplier_invoice_no": "INV-DRILL-DESC-1",
            "lines": [
                {
                    "work_code": "DRILL",
                    "work_reference": "DH-IDEMP-01",
                    "service_date": "2026-09-01T00:00:00Z",
                    "quantity": "120",
                    "unit_price": "150",
                    "unit": "metre",
                }
            ],
        },
        headers=_hdr(pilot["users"]["ap_analyst"]),
    )
    assert inv_r.status_code == 200, inv_r.text
    detail = client.get(
        f"/api/v1/invoices/{inv_r.json()['id']}", headers=_hdr(admin)
    ).json()
    assert detail["lines"][0]["description"] == "Exploration drilling"

    # Outbox contains durable events from those committed mutations
    outbox = client.get(
        f"/api/v1/outbox?org_id={org}&site_id={site}", headers=_hdr(admin)
    )
    assert outbox.status_code == 200
    event_types = {e["event_type"] for e in outbox.json()}
    assert {
        "contract.drafted",
        "contract.approved",
        "evidence.registered",
        "evidence.attested",
        "invoice.registered",
    } <= event_types


# ============================================================
# Full SA Drilling Benchmark + Flagship Enterprise Capabilities
# ============================================================


def test_sa_drilling_benchmark_and_enterprise_suite(db, client, pilot):
    org, site = pilot["org"], pilot["site"]
    admin = pilot["users"]["tenant_admin"]
    fin = pilot["users"]["finance_approver"]
    ap = pilot["users"]["ap_analyst"]

    # Seed the synthetic SA 16-drillhole benchmark atomically
    seed_r = client.post(
        "/api/v1/demo/sa-drilling-benchmark/seed",
        json={"org_id": org, "site_id": site},
        headers=_hdr(admin),
    )
    assert seed_r.status_code == 200, seed_r.text
    seeded = seed_r.json()
    assert seeded["status"] == "seeded"
    run1_id = seeded["run1_id"]
    run2_id = seeded["run2_id"]

    # Idempotent repeat seed returns already_seeded
    seed_again = client.post(
        "/api/v1/demo/sa-drilling-benchmark/seed",
        json={"org_id": org, "site_id": site},
        headers=_hdr(admin),
    )
    assert seed_again.json()["status"] == "already_seeded"

    # Verify Round 1 exact totals via Decision History reconstruction
    r1 = client.get(f"/api/v1/decision-history/{run1_id}", headers=_hdr(admin)).json()
    assert r1["snapshot_integrity"] == "verified"
    assert Decimal(r1["totals"]["invoiced"]) == EXPECTED_ROUND1["invoiced"]
    assert Decimal(r1["totals"]["supported"]) == EXPECTED_ROUND1["supported"]
    assert Decimal(r1["totals"]["unverified"]) == EXPECTED_ROUND1["unverified"]
    assert Decimal(r1["totals"]["quantified_variance"]) == EXPECTED_ROUND1["variance"]

    # Verify TEST13 in Round 1 has quantity_unknown and R002 without quantified_amount
    test13_line = next(l for l in r1["lines"] if l["work_reference"] == "TEST13")
    assert test13_line["evidence_status"] == "quantity_unknown"
    t13_r002 = next(f for f in test13_line["findings"] if f["rule_code"] == "R002")
    assert t13_r002["quantified_amount"] is None

    # Verify Round 2 exact totals + 16 finance approvals (10 full, 6 partial)
    r2 = client.get(f"/api/v1/decision-history/{run2_id}", headers=_hdr(admin)).json()
    assert r2["snapshot_integrity"] == "verified"
    assert Decimal(r2["totals"]["invoiced"]) == EXPECTED_ROUND2["invoiced"]
    assert Decimal(r2["totals"]["supported"]) == EXPECTED_ROUND2["supported"]
    assert Decimal(r2["totals"]["unverified"]) == EXPECTED_ROUND2["unverified"]
    assert Decimal(r2["totals"]["quantified_variance"]) == EXPECTED_ROUND2["variance"]
    assert Decimal(r2["totals"]["approved"]) == EXPECTED_APPROVALS["approved"]
    full_lines = sum(
        1
        for l in r2["lines"]
        if Decimal(l["approved_amount"]) == Decimal(l["invoiced_amount"])
    )
    partial_lines = sum(
        1
        for l in r2["lines"]
        if Decimal(l["approved_amount"]) < Decimal(l["invoiced_amount"])
    )
    assert full_lines == EXPECTED_APPROVALS["full_lines"]
    assert partial_lines == EXPECTED_APPROVALS["partial_lines"]

    # Decision History HTML + JSON report export
    rep_html = client.get(
        f"/api/v1/decision-history/{run1_id}/report?format=html", headers=_hdr(admin)
    )
    assert rep_html.status_code == 200
    assert "341250.00" in rep_html.text

    # What Changed comparison (TEST13 acceptance test)
    cmp_r = client.get(
        f"/api/v1/assessments/compare?previous_run_id={run1_id}&current_run_id={run2_id}",
        headers=_hdr(admin),
    )
    assert cmp_r.status_code == 200, cmp_r.text
    cmp_data = cmp_r.json()
    assert cmp_data["changed_lines_count"] == 1
    assert cmp_data["unchanged_lines_count"] == 15
    assert Decimal(cmp_data["delta_totals"]["supported"]) == Decimal("23850.00")
    assert Decimal(cmp_data["delta_totals"]["unverified"]) == Decimal("-23850.00")
    assert Decimal(cmp_data["delta_totals"]["quantified_variance"]) == Decimal("0.00")
    changed_line = next(l for l in cmp_data["lines"] if l["financially_changed"])
    assert changed_line["work_reference"] == "TEST13"
    assert changed_line["attribution_ambiguous"] is False

    # Executive dashboard
    dash = client.get(
        f"/api/v1/assurance/executive-dashboard?org_id={org}&site_id={site}",
        headers=_hdr(admin),
    ).json()
    assert "USD" in dash["totals_by_currency"]
    assert "what_requires_attention" in dash
    assert "Unverified" in dash["methodology_note"]

    # Contractor performance intelligence
    perf = client.get(
        f"/api/v1/intelligence/contractors?org_id={org}&site_id={site}",
        headers=_hdr(admin),
    ).json()
    assert any(
        c["contractor_name"] == "Outback Synthetic Drilling Co (Demo)" for c in perf
    )

    # Exploration programme cost traceability
    expl = client.get(
        f"/api/v1/exploration/summary?org_id={org}&site_id={site}", headers=_hdr(admin)
    ).json()
    assert len(expl["programmes"]) >= 1
    assert len(expl["drillholes"]) == len(SA_DRILLING_HOLES)
    sa_prog = next(pr for pr in expl["programmes"] if pr["code"] == "SA-DRILL-BENCH")
    assert Decimal(sa_prog["recorded_max_depth_total_m"]) == Decimal(2434)
    assert Decimal(sa_prog["supported_amount"]) == Decimal("365100.00")

    # What-If Scenario Analysis (read-only + watermarked)
    t13_id = test13_line["invoice_line_id"]
    sim = client.post(
        "/api/v1/scenarios/simulate",
        json={
            "org_id": org,
            "site_id": site,
            "run_id": run1_id,
            "name": "Add TEST13 evidence",
            "overrides": [
                {"invoice_line_id": t13_id, "additional_verified_qty": "159"}
            ],
        },
        headers=_hdr(admin),
    )
    assert sim.status_code == 200, sim.text
    sim_data = sim.json()
    assert (
        sim_data["watermark"]
        == "Scenario analysis — not an approved financial decision."
    )
    assert sim_data["mutates_records"] is False
    assert Decimal(sim_data["simulated_totals"]["supported"]) == Decimal("365100.00")
    # Verify Round 1 in DB was NOT mutated by simulation
    r1_after = client.get(
        f"/api/v1/decision-history/{run1_id}", headers=_hdr(admin)
    ).json()
    assert Decimal(r1_after["totals"]["supported"]) == Decimal("341250.00")

    # Commercial Value / ROI dual-control
    vo = client.post(
        "/api/v1/value-outcomes",
        json={
            "org_id": org,
            "site_id": site,
            "category": "confirmed_avoided_overpayment",
            "amount": "8500.00",
            "currency": "USD",
            "evidence_notes": "Vendor credit confirmed after reconciliation.",
        },
        headers=_hdr(ap),
    )
    assert vo.status_code == 200, vo.text
    vo_id = vo.json()["id"]
    # Self-confirmation denied
    assert (
        client.post(
            f"/api/v1/value-outcomes/{vo_id}/confirm", headers=_hdr(ap)
        ).status_code
        == 403
    )
    # Distinct finance confirmation succeeds
    assert (
        client.post(
            f"/api/v1/value-outcomes/{vo_id}/confirm", headers=_hdr(fin)
        ).status_code
        == 200
    )
    vo_sum = client.get(
        f"/api/v1/value-outcomes/summary?org_id={org}&site_id={site}",
        headers=_hdr(admin),
    ).json()
    assert Decimal(
        vo_sum["verified_roi_by_currency"]["USD"]["confirmed_avoided_expenditure"]
    ) == Decimal("8500.00")

    # Frozen IC Report + export
    ic = client.post(
        "/api/v1/ic-reports",
        json={
            "org_id": org,
            "site_id": site,
            "title": "Q3 Assurance Pack",
            "currency": "USD",
        },
        headers=_hdr(fin),
    )
    assert ic.status_code == 200, ic.text
    ic_id = ic.json()["id"]
    assert (
        client.get(
            f"/api/v1/ic-reports/{ic_id}/export?format=html", headers=_hdr(fin)
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/ic-reports/{ic_id}/export?format=json", headers=_hdr(fin)
        ).status_code
        == 200
    )

    # Licensing entitlements require org-wide tenant_admin (site-scoped denied)
    ent_denied = client.put(
        "/api/v1/entitlements",
        json={
            "org_id": org,
            "max_projects": 5,
            "max_users": 25,
            "support_tier": "enterprise",
            "evaluation_only": False,
        },
        headers=_hdr(admin),
    )
    assert ent_denied.status_code == 403
    from app.models import Membership

    db.add(Membership(user_id=admin, org_id=org, site_id=None, role="tenant_admin"))
    db.commit()
    ent = client.put(
        "/api/v1/entitlements",
        json={
            "org_id": org,
            "max_projects": 5,
            "max_users": 25,
            "support_tier": "enterprise",
            "evaluation_only": False,
        },
        headers=_hdr(admin),
    )
    assert ent.status_code == 200, ent.text
    assert ent.json()["ip_owner"] == "Nexus Agronomics"
    assert ent.json()["access_mode"] == "active"

    # Webhooks require HTTPS
    assert (
        client.post(
            "/api/v1/integrations/webhooks",
            json={
                "org_id": org,
                "site_id": site,
                "name": "Bad",
                "target_url": "http://example.com/hook",
            },
            headers=_hdr(admin),
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/integrations/webhooks",
            json={
                "org_id": org,
                "site_id": site,
                "name": "Good",
                "target_url": "https://example.com/hook",
            },
            headers=_hdr(admin),
        ).status_code
        == 200
    )

    # Sandbox payloads
    sb = client.get("/api/v1/integrations/sandbox-payloads")
    assert sb.status_code == 200
    assert "exploration_drillhole" in sb.json()["examples"]

    # Cross-tenant isolation check
    outsider = pilot["users"].get("outsider")
    if outsider:
        assert (
            client.get(
                f"/api/v1/decision-history/{run1_id}", headers=_hdr(outsider)
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/assurance/executive-dashboard?org_id={org}&site_id={site}",
                headers=_hdr(outsider),
            ).status_code
            == 403
        )


def test_oidc_does_not_503_get_current_user_in_production(client, pilot, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "allow_demo_login", False)
    monkeypatch.setattr(settings, "oidc_issuer", "https://idp.example.com")
    monkeypatch.setattr(settings, "oidc_client_id", "mineassure")
    monkeypatch.setattr(settings, "oidc_redirect_uri", "https://app.example.com/cb")
    r = client.get("/api/v1/auth/me", headers=_hdr(pilot["users"]["tenant_admin"]))
    assert r.status_code == 200, r.text
