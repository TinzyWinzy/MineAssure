"""Statutory deadlines, amendment impact tasks and ingestion provenance."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from test_file_workflow import stage
from test_persistence import run_invoice

from app.models import WorkPackage, WorkRecord


def create_si(client, pilot, number="SI 21"):
    response = client.post(
        "/api/v1/statutory-instruments",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "title": "Synthetic impact instrument",
            "si_number": number,
            "si_year": 2026,
            "issuing_authority": "Synthetic issuing authority",
            "status": "current",
            "verification_status": "official_verified",
            "source_url": "https://example.invalid/si.pdf",
        },
        headers=pilot["headers"]("tenant_admin"),
    )
    assert response.status_code == 200, response.text
    return response.json()


def create_obligation(client, pilot, instrument_id, due_at, provision="Section 4"):
    response = client.post(
        "/api/v1/regulatory-obligations",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "statutory_instrument_id": instrument_id,
            "provision_ref": provision,
            "summary": "Synthetic obligation summary",
            "responsible_owner_id": pilot["users"]["operations_verifier"],
            "due_at": due_at.isoformat(),
        },
        headers=pilot["headers"]("tenant_admin"),
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_deadline_surfacing_buckets(client, db, pilot):
    now = datetime.now(UTC)
    instrument = create_si(client, pilot)
    overdue = create_obligation(
        client, pilot, instrument["id"], now - timedelta(days=1)
    )
    future = create_obligation(
        client,
        pilot,
        instrument["id"],
        now + timedelta(days=90),
        provision="Section 9",
    )
    clarification = client.post(
        "/api/v1/clarification-requests",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "subject": "Deadline clarification",
            "question": "Which record proves the deadline?",
            "due_at": (now + timedelta(days=1)).isoformat(),
        },
        headers=pilot["headers"]("operations_verifier"),
    ).json()
    submitted = client.post(
        f"/api/v1/clarification-requests/{clarification['id']}/transition",
        json={"status": "submitted", "expected_revision": 1},
        headers=pilot["headers"]("operations_verifier"),
    )
    assert submitted.status_code == 200, submitted.text

    response = client.get(
        "/api/v1/governance/deadlines",
        params={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "within_days": 30,
        },
        headers=pilot["headers"]("auditor"),
    )
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    by_id = {item["id"]: item for item in items}
    assert by_id[overdue["id"]]["due_bucket"] == "overdue"
    assert by_id[overdue["id"]]["days_until_due"] == -1
    assert by_id[clarification["id"]]["due_bucket"] == "due_soon"
    assert future["id"] not in by_id


def test_amendment_creates_obligation_contract_and_finding_tasks(client, db, pilot):
    invoice, _line = pilot["invoice"]()
    pilot["evidence"]()
    run_invoice(client, pilot, invoice)

    instrument = create_si(client, pilot)
    create_obligation(
        client, pilot, instrument["id"], datetime.now(UTC) + timedelta(days=3)
    )

    amendment = client.post(
        f"/api/v1/statutory-instruments/{instrument['id']}/amendments",
        json={
            "title": "Synthetic impact instrument amended",
            "si_number": "SI 21",
            "si_year": 2026,
            "status": "amended",
            "document_version": "2",
            "relationship_type": "amends",
            "source_url": "https://example.invalid/si-v2.pdf",
        },
        headers=pilot["headers"]("tenant_admin"),
    )
    assert amendment.status_code == 200, amendment.text

    tasks = client.get(
        "/api/v1/impact-review-tasks",
        params={"org_id": pilot["org"], "site_id": pilot["site"]},
        headers=pilot["headers"]("auditor"),
    )
    assert tasks.status_code == 200, tasks.text
    rows = tasks.json()
    assert {"obligation", "contract", "finding"} <= {
        row["subject_type"] for row in rows
    }
    obligation_task = next(row for row in rows if row["subject_type"] == "obligation")
    assert obligation_task["assignee_user_id"] == pilot["users"]["operations_verifier"]

    inbox = client.get(
        "/api/v1/notifications",
        params={"org_id": pilot["org"], "site_id": pilot["site"]},
        headers=pilot["headers"]("operations_verifier"),
    ).json()
    assert any(item["kind"] == "impact_review_required" for item in inbox)

    wrong_actor = client.post(
        f"/api/v1/impact-review-tasks/{obligation_task['id']}/transition",
        json={
            "status": "under_review",
            "expected_revision": obligation_task["revision"],
        },
        headers=pilot["headers"]("ap_analyst"),
    )
    assert wrong_actor.status_code == 403

    reviewing = client.post(
        f"/api/v1/impact-review-tasks/{obligation_task['id']}/transition",
        json={
            "status": "under_review",
            "expected_revision": obligation_task["revision"],
        },
        headers=pilot["headers"]("operations_verifier"),
    )
    assert reviewing.status_code == 200, reviewing.text
    completed = client.post(
        f"/api/v1/impact-review-tasks/{obligation_task['id']}/transition",
        json={
            "status": "completed",
            "expected_revision": reviewing.json()["revision"],
            "resolution_notes": "Synthetic impact reviewed with no operational change",
        },
        headers=pilot["headers"]("operations_verifier"),
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["completed_by"] == pilot["users"]["operations_verifier"]


def test_ingestion_maps_work_package_and_field_provenance(client, db, pilot):
    package = client.post(
        "/api/v1/work-packages",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "contract_id": pilot["contract"].id,
            "code": "DRILL-1",
            "name": "Synthetic drilling",
            "unit": "hour",
            "planned_quantity": "100",
        },
        headers=pilot["headers"]("contract_preparer"),
    )
    assert package.status_code == 200, package.text

    raw = (
        b"work_reference,work_code,quantity,service_date,unit,Package,Location,Category,SourceType,Lat,Lng\n"
        b"FIELD-1,EQ-HIRE,12,2026-10-10,hour,DRILL-1,Pad A,shift_record,system_derived,-17.8,31.0\n"
    )
    staged = stage(client, pilot, raw)
    assert staged.status_code == 200, staged.text
    batch = staged.json()
    assert "work_package_code" in batch["optional_columns"]
    mapping = {
        "work_reference": "work_reference",
        "work_code": "work_code",
        "quantity": "quantity",
        "service_date": "service_date",
        "unit": "unit",
        "work_package_code": "Package",
        "location_ref": "Location",
        "evidence_category": "Category",
        "source_type": "SourceType",
        "gps_latitude": "Lat",
        "gps_longitude": "Lng",
    }
    validated = client.post(
        f"/api/v1/ingestion/{batch['id']}/validate",
        json={"mapping": mapping},
        headers=pilot["headers"]("operations_verifier"),
    )
    assert validated.status_code == 200, validated.text
    assert validated.json()["status"] == "ready", validated.json()["errors"]
    committed = client.post(
        f"/api/v1/ingestion/{batch['id']}/commit",
        json={},
        headers=pilot["headers"]("operations_verifier"),
    )
    assert committed.status_code == 200, committed.text
    record = db.query(WorkRecord).filter_by(import_batch_id=batch["id"]).one()
    assert record.work_package_id == package.json()["id"]
    assert record.location_ref == "Pad A"
    assert record.evidence_category == "shift_record"
    assert record.source_type == "system_derived"
    assert record.gps_latitude == Decimal("-17.8")

    normalized = client.get(
        f"/api/v1/ingestion/{batch['id']}/download/normalized",
        headers=pilot["headers"]("auditor"),
    )
    assert "location_ref" in normalized.text
    assert "Pad A" in normalized.text


def test_ingestion_rejects_unknown_package_code(client, db, pilot):
    raw = (
        b"work_reference,work_code,quantity,service_date,unit,Package\n"
        b"FIELD-2,EQ-HIRE,12,2026-10-10,hour,MISSING\n"
    )
    batch = stage(client, pilot, raw).json()
    validated = client.post(
        f"/api/v1/ingestion/{batch['id']}/validate",
        json={
            "mapping": {
                "work_reference": "work_reference",
                "work_code": "work_code",
                "quantity": "quantity",
                "service_date": "service_date",
                "unit": "unit",
                "work_package_code": "Package",
            }
        },
        headers=pilot["headers"]("operations_verifier"),
    )
    assert validated.status_code == 200, validated.text
    body = validated.json()
    assert body["status"] == "rejected"
    assert any("Unknown work package" in error["message"] for error in body["errors"])
    assert db.query(WorkPackage).count() == 0
