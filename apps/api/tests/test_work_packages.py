"""Work packages and field evidence provenance tests."""

from decimal import Decimal

from app.models import AuditEvent, WorkRecord


def create_package(client, pilot, headers=None, **extra):
    body = {
        "org_id": pilot["org"],
        "site_id": pilot["site"],
        "contract_id": pilot["contract"].id,
        "code": "DRILL-001",
        "name": "Synthetic drilling programme",
        "unit": "hour",
        "planned_quantity": "200",
        "verifier_user_id": pilot["users"]["operations_verifier"],
        "required_evidence": "Shift log with equipment hours",
        **extra,
    }
    return client.post(
        "/api/v1/work-packages",
        json=body,
        headers=headers or pilot["headers"]("contract_preparer"),
    )


def create_evidence(client, pilot, package_id, headers=None, **extra):
    body = {
        "org_id": pilot["org"],
        "site_id": pilot["site"],
        "contract_id": pilot["contract"].id,
        "work_code": "EQ-HIRE",
        "work_reference": "SHIFT-PKG-1",
        "quantity": "40",
        "service_date": "2026-10-10T00:00:00Z",
        "unit": "hour",
        "work_package_id": package_id,
        "location_ref": "Synthetic pad A",
        "equipment_ref": "Rig 1",
        "operator_ref": "Operator A",
        "source_system": "Synthetic dispatch export",
        "gps_latitude": "-17.8252000",
        "gps_longitude": "31.0335000",
        **extra,
    }
    return client.post(
        "/api/v1/evidence",
        json=body,
        headers=headers or pilot["headers"]("operations_verifier"),
    )


def test_package_creation_progress_and_update(client, db, pilot):
    created = create_package(client, pilot)
    assert created.status_code == 200, created.text
    package = created.json()
    assert package["status"] == "planned"
    assert package["contractor_id"] == pilot["contract"].contractor_id
    assert Decimal(package["attested_quantity"]) == 0

    duplicate = create_package(client, pilot)
    assert duplicate.status_code == 409

    evidence = create_evidence(client, pilot, package["id"])
    assert evidence.status_code == 200, evidence.text
    record = db.get(WorkRecord, evidence.json()["id"])
    record.status = "attested"
    record.attested_by = pilot["users"]["operations_verifier"]
    db.flush()

    listed = client.get(
        f"/api/v1/work-packages?org_id={pilot['org']}&site_id={pilot['site']}",
        headers=pilot["headers"]("auditor"),
    )
    assert listed.status_code == 200, listed.text
    row = listed.json()[0]
    assert Decimal(row["attested_quantity"]) == Decimal(40)
    assert Decimal(row["remaining_attested_quantity"]) == Decimal(160)

    stale = client.patch(
        f"/api/v1/work-packages/{package['id']}",
        json={"expected_revision": 99, "status": "active"},
        headers=pilot["headers"]("contract_approver"),
    )
    assert stale.status_code == 409
    updated = client.patch(
        f"/api/v1/work-packages/{package['id']}",
        json={"expected_revision": row["revision"], "status": "active"},
        headers=pilot["headers"]("contract_approver"),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["status"] == "active"
    actions = {
        event.action
        for event in db.query(AuditEvent).filter_by(entity_id=package["id"])
    }
    assert actions == {"work_package.created", "work_package.updated"}


def test_evidence_package_and_gps_guards(client, db, pilot):
    package = create_package(client, pilot).json()
    unit_mismatch = create_evidence(client, pilot, package["id"], unit="tonne")
    assert unit_mismatch.status_code == 422
    gps_partial = create_evidence(client, pilot, package["id"], gps_longitude=None)
    assert gps_partial.status_code == 422
    wrong_contract = create_evidence(
        client, pilot, package["id"], contract_id=pilot["id"]("missing-contract")
    )
    assert wrong_contract.status_code == 404

    evidence = create_evidence(client, pilot, package["id"])
    assert evidence.status_code == 200, evidence.text
    listed = client.get(
        f"/api/v1/evidence?org_id={pilot['org']}&site_id={pilot['site']}",
        headers=pilot["headers"]("auditor"),
    )
    assert listed.status_code == 200, listed.text
    row = next(item for item in listed.json() if item["id"] == evidence.json()["id"])
    assert row["work_package_id"] == package["id"]
    assert row["location_ref"] == "Synthetic pad A"
    assert row["source_type"] == "contractor_reported"
    assert row["evidence_quality"] == "contractor_reported"
    assert row["source_record_id"] == "SHIFT-PKG-1"


def test_outsider_cannot_use_work_packages(client, db, pilot):
    denied_create = create_package(client, pilot, headers=pilot["headers"]("outsider"))
    assert denied_create.status_code == 403
    denied_list = client.get(
        f"/api/v1/work-packages?org_id={pilot['org']}&site_id={pilot['site']}",
        headers=pilot["headers"]("outsider"),
    )
    assert denied_list.status_code == 403
