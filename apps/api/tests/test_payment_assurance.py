"""Unified payment assurance report and dashboard measure tests."""

from decimal import Decimal

from app.models import Reversal


def run_invoice(client, pilot, invoice):
    response = client.post(
        "/api/v1/reconciliation/runs",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "invoice_id": invoice.id,
        },
        headers=pilot["headers"](),
    )
    assert response.status_code == 200, response.text
    return response.json()


def approve(client, pilot, run, line, amount="30000"):
    response = client.post(
        "/api/v1/approvals",
        json={
            "run_id": run["id"],
            "invoice_line_id": line.id,
            "decision": "approved",
            "amount": amount,
            "reason": "Independent financial review of synthetic pilot evidence",
            "run_version": run["version"],
        },
        headers=pilot["headers"]("finance_approver"),
    )
    assert response.status_code == 200, response.text
    return response.json()


def report(client, pilot, **params):
    response = client.get(
        "/api/v1/payment-assurance/report",
        params={"org_id": pilot["org"], "site_id": pilot["site"], **params},
        headers=pilot["headers"]("auditor"),
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_golden_line_assessment_disposition_and_outcomes(client, db, pilot):
    invoice, _line = pilot["invoice"]()
    pilot["evidence"]()
    run = run_invoice(client, pilot, invoice)

    body = report(client, pilot)
    assert body["coverage"]["line_count"] == 1
    assert body["coverage"]["evidence_coverage_percent"] == "100.00"
    assert body["totals_by_currency"]["USD"]["invoiced_amount"] == "40000.00"
    assert body["totals_by_currency"]["USD"]["supported_amount"] == "34800.00"
    assert body["totals_by_currency"]["USD"]["quantified_variance"] == "5200.00"
    row = body["disposition"][0]
    assert row["assessment_status"] == "supported_with_exceptions"
    assert row["disposition"] == "unresolved"
    assert row["supported_quantity"] == "145"
    assert {finding["rule_code"] for finding in row["findings"]} >= {"R001", "R002"}
    assert (
        "does not authorise payment"
        in body["scope_and_limitations"]["non_authorisation_statement"]
    )

    outcomes = client.get(
        f"/api/v1/reconciliation/runs/{run['id']}/outcomes",
        headers=pilot["headers"](),
    )
    assert outcomes.status_code == 200, outcomes.text
    outcome = outcomes.json()
    assert outcome["lines"][0]["assessment_status"] == "supported_with_exceptions"
    assert outcome["lines"][0]["disposition"] == "unresolved"
    assert outcome["lines"][0]["supported_quantity"] == "145"
    assert outcome["lines"][0]["calculation_steps"][1]["unit"] == "hour"
    assert outcome["assessment_counts"] == {"supported_with_exceptions": 1}


def test_partial_approval_reversal_and_dashboard_measures(client, db, pilot):
    invoice, line = pilot["invoice"]()
    pilot["evidence"]()
    run = run_invoice(client, pilot, invoice)
    approval = approve(client, pilot, run, line, "30000")
    db.add(
        Reversal(
            org_id=pilot["org"],
            site_id=pilot["site"],
            approval_id=approval["id"],
            amount=Decimal(4800),
            currency="USD",
            reason="Synthetic correction reversing part of the approval",
            status="approved",
            requested_by=pilot["users"]["ap_analyst"],
            decided_by=pilot["users"]["finance_approver"],
            decision_reason="Reviewed against the original evidence",
        )
    )
    db.flush()

    body = report(client, pilot)
    row = body["disposition"][0]
    assert row["disposition"] == "adjusted"
    assert row["approved_amount"] == "30000.00"
    assert row["reversed_amount"] == "4800.00"
    assert row["net_approved_amount"] == "25200.00"
    assert len(row["reversals"]) == 1
    assert body["totals_by_currency"]["USD"]["reversed_amount"] == "4800.00"
    assert body["scope_and_limitations"]["data_gaps"]["lines_without_current_run"] == 0

    dashboard = client.get(
        "/api/v1/dashboard",
        params={"org_id": pilot["org"], "site_id": pilot["site"]},
        headers=pilot["headers"](),
    )
    assert dashboard.status_code == 200, dashboard.text
    payload = dashboard.json()
    assert payload["measures_by_currency"]["USD"]["payment_adjustments"] == "10000.00"
    assert (
        payload["measures_by_currency"]["USD"]["potential_discrepancy_value"]
        == "5200.00"
    )
    assert payload["measures_by_currency"]["USD"]["reversed_amount"] == "4800.00"
    assert payload["measures"]["confirmed_incorrect_charges"] is None
    assert payload["measures"]["credits_or_recoveries"] is None
    trend = payload["trends"][-1]
    assert trend["currency"] == "USD"
    assert trend["approved_amount"] == "30000.00"
    assert trend["reversed_amount"] == "4800.00"


def test_unassessed_and_missing_evidence_lines_stay_in_coverage(client, db, pilot):
    invoice, _line = pilot["invoice"]()
    pilot["evidence"]()
    run_invoice(client, pilot, invoice)
    missing_invoice, missing_line = pilot["invoice"](
        name="B", hours="10", rate="240", ref="NO-SOURCE"
    )

    body = report(client, pilot)
    assert body["coverage"]["line_count"] == 2
    assert body["scope_and_limitations"]["data_gaps"]["lines_without_current_run"] == 1
    missing = next(
        row for row in body["disposition"] if row["invoice_line_id"] == missing_line.id
    )
    assert missing["assessment_status"] == "insufficient_supporting_evidence"
    assert missing["disposition"] == "awaiting_evidence"
    assert missing["invoiced_amount"] == "2400.00"
    assert missing["unverified_amount"] == "2400.00"

    filtered = report(client, pilot, disposition="awaiting_evidence", limit=1)
    assert filtered["count"] == 1
    assert filtered["disposition"][0]["invoice_line_id"] == missing_line.id

    run_missing = run_invoice(client, pilot, missing_invoice)
    assert run_missing["id"]
    after_run = report(client, pilot, disposition="awaiting_evidence")
    assert after_run["count"] == 1
    assert (
        after_run["disposition"][0]["assessment_status"]
        == "insufficient_supporting_evidence"
    )


def test_open_dispute_drives_investigation_and_disputed_disposition(client, db, pilot):
    invoice, line = pilot["invoice"]()
    pilot["evidence"]()
    run_invoice(client, pilot, invoice)
    dispute = client.post(
        "/api/v1/disputes",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "invoice_line_id": line.id,
            "counterparty": "Acme Equipment Hire",
            "grounds": "Contested hours on shift A",
            "amount": "1000",
        },
        headers=pilot["headers"]("ap_analyst"),
    )
    assert dispute.status_code == 200, dispute.text

    body = report(client, pilot)
    row = body["disposition"][0]
    assert row["assessment_status"] == "requires_investigation"
    assert row["disposition"] == "disputed"
    assert row["dispute"]["status"] == "open"
    assert body["totals_by_currency"]["USD"]["disputed_amount"] == "1000.00"

    outsider = client.get(
        "/api/v1/payment-assurance/report",
        params={"org_id": pilot["org"], "site_id": pilot["site"]},
        headers=pilot["headers"]("outsider"),
    )
    assert outsider.status_code == 403
