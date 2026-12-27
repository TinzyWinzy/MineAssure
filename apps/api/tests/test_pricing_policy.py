"""Governed units, pricing policies, lifecycle and evidence categories."""

from decimal import Decimal

from app.models import WorkRecord


def create_policy_contract(client, pilot, **extra):
    body = {
        "org_id": pilot["org"],
        "site_id": pilot["site"],
        "contractor_id": pilot["contract"].contractor_id,
        "title": "Synthetic sampling contract",
        "effective_from": "2026-01-01T00:00:00Z",
        "rate": "240",
        "work_code": "SAMPLE",
        "unit": "sample",
        "minimum_hours": "10",
        "minimum_explicit": True,
        "tax_treatment": "inclusive",
        "tax_rate_percent": "20",
        **extra,
    }
    return client.post(
        "/api/v1/contracts",
        json=body,
        headers=pilot["headers"]("contract_preparer"),
    )


def approve_contract(client, pilot, contract_id):
    response = client.post(
        f"/api/v1/contracts/{contract_id}/approve",
        headers=pilot["headers"]("contract_approver"),
    )
    assert response.status_code == 200, response.text
    return response.json()


def add_attested_evidence(client, db, pilot, contract_id, reference, quantity):
    created = client.post(
        "/api/v1/evidence",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "contract_id": contract_id,
            "work_code": "SAMPLE",
            "work_reference": reference,
            "quantity": quantity,
            "service_date": "2026-10-10T00:00:00Z",
            "unit": "sample",
            "evidence_category": "sample_dispatch",
            "source_type": "system_derived",
        },
        headers=pilot["headers"]("operations_verifier"),
    )
    assert created.status_code == 200, created.text
    record_id = created.json()["id"]
    # The pilot fixture has one operations verifier identity. Reassign the
    # creator to the AP user so the real attestation endpoint can prove the
    # independent attestation path rather than a direct status write.
    record = db.get(WorkRecord, record_id)
    record.created_by = pilot["users"]["ap_analyst"]
    db.flush()
    attested = client.post(
        f"/api/v1/evidence/{record_id}/attest",
        headers=pilot["headers"]("operations_verifier"),
    )
    assert attested.status_code == 200, attested.text
    return record_id


def add_invoice_and_run(client, pilot, contract_id, reference, quantity="10"):
    created = client.post(
        "/api/v1/invoices",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "contract_id": contract_id,
            "supplier_invoice_no": reference,
            "lines": [
                {
                    "work_code": "SAMPLE",
                    "service_date": "2026-10-10T00:00:00Z",
                    "quantity": quantity,
                    "unit_price": "240",
                    "work_reference": reference,
                    "unit": "sample",
                }
            ],
        },
        headers=pilot["headers"]("ap_analyst"),
    )
    assert created.status_code == 200, created.text
    run = client.post(
        "/api/v1/reconciliation/runs",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "invoice_id": created.json()["id"],
        },
        headers=pilot["headers"]("ap_analyst"),
    )
    assert run.status_code == 200, run.text
    return run.json()


def test_minimum_and_inclusive_tax_flow_through_outcomes(client, db, pilot):
    created = create_policy_contract(client, pilot)
    assert created.status_code == 200, created.text
    contract_id = created.json()["id"]
    assert created.json()["lifecycle_status"] == "draft"
    approved = approve_contract(client, pilot, contract_id)
    assert approved["lifecycle_status"] == "active"

    reference = "SAMPLE-MIN-1"
    add_attested_evidence(client, db, pilot, contract_id, reference, "5")
    run = add_invoice_and_run(client, pilot, contract_id, reference)
    result = run["results"][0]
    assert Decimal(result["supported_amount"]) == Decimal("2400.00")
    assert Decimal(result["quantified_variance"]) == 0
    assert "R009" in {finding["rule_code"] for finding in result["findings"]}

    outcomes = client.get(
        f"/api/v1/reconciliation/runs/{run['id']}/outcomes",
        headers=pilot["headers"]("auditor"),
    )
    assert outcomes.status_code == 200, outcomes.text
    body = outcomes.json()
    line = body["lines"][0]
    assert line["minimum_applied"] is True
    assert line["tax_treatment"] == "inclusive"
    assert line["supported_ex_tax_amount"] == "2000.00"
    assert line["tax_amount"] == "400.00"
    assert line["gross_supported_amount"] == "2400.00"
    assert any(
        step["label"] == "Tax decomposition" for step in line["calculation_steps"]
    )


def test_suspended_lifecycle_blocks_new_reconciliation_support(client, db, pilot):
    contract_id = create_policy_contract(client, pilot).json()["id"]
    approve_contract(client, pilot, contract_id)
    suspended = client.post(
        f"/api/v1/contracts/{contract_id}/versions/{pilot['cv'].id}/lifecycle",
        json={"status": "suspended", "expected_lifecycle_status": "active"},
        headers=pilot["headers"]("contract_approver"),
    )
    # The version id in the URL above is intentionally the pilot fixture
    # version, so it must 404 rather than suspend the wrong contract.
    assert suspended.status_code == 404

    versions = client.get(
        f"/api/v1/contracts/{contract_id}/versions",
        headers=pilot["headers"]("auditor"),
    ).json()
    version_id = versions[0]["id"]
    suspended = client.post(
        f"/api/v1/contracts/{contract_id}/versions/{version_id}/lifecycle",
        json={"status": "suspended", "expected_lifecycle_status": "active"},
        headers=pilot["headers"]("contract_approver"),
    )
    assert suspended.status_code == 200, suspended.text
    assert suspended.json()["lifecycle_status"] == "suspended"

    reference = "SAMPLE-SUSP-1"
    add_attested_evidence(client, db, pilot, contract_id, reference, "10")
    run = add_invoice_and_run(client, pilot, contract_id, reference)
    result = run["results"][0]
    assert Decimal(result["supported_amount"]) == 0
    assert Decimal(result["unverified_amount"]) == Decimal("2400.00")

    reactivated = client.post(
        f"/api/v1/contracts/{contract_id}/versions/{version_id}/lifecycle",
        json={"status": "active", "expected_lifecycle_status": "suspended"},
        headers=pilot["headers"]("contract_approver"),
    )
    assert reactivated.status_code == 200, reactivated.text


def test_pricing_and_category_guards(client, db, pilot):
    missing_minimum = create_policy_contract(
        client, pilot, minimum_hours=None, title="Missing minimum"
    )
    assert missing_minimum.status_code == 422
    conflict = create_policy_contract(
        client,
        pilot,
        title="Minimum above cap",
        cap_hours="5",
    )
    assert conflict.status_code == 422
    bad_unit = create_policy_contract(client, pilot, unit="fortnight", title="Bad unit")
    assert bad_unit.status_code == 422

    bad_category = client.post(
        "/api/v1/evidence",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "contract_id": pilot["contract"].id,
            "work_code": "EQ-HIRE",
            "work_reference": "BAD-CATEGORY",
            "quantity": "1",
            "service_date": "2026-10-10T00:00:00Z",
            "unit": "hour",
            "evidence_category": "invented_category",
        },
        headers=pilot["headers"]("operations_verifier"),
    )
    assert bad_category.status_code == 422
