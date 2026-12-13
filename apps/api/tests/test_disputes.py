"""Contractor dispute register, authority and state machine tests."""

import hashlib
import json

from app.attestation import canonical_payload
from app.models import AuditEvent, Dispute


def run_invoice(client, pilot, invoice):
    return client.post(
        "/api/v1/reconciliation/runs",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "invoice_id": invoice.id,
        },
        headers=pilot["headers"](),
    ).json()


def create_dispute(client, pilot, line, headers=None, amount="1000", **extra):
    return client.post(
        "/api/v1/disputes",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "invoice_line_id": line.id,
            "counterparty": "Acme Equipment Hire",
            "grounds": "Contested hours on shift A",
            "amount": amount,
            **extra,
        },
        headers=headers or pilot["headers"]("ap_analyst"),
    )


def transition(
    client, pilot, dispute_id, status, revision, headers=None, resolution=None
):
    return client.post(
        f"/api/v1/disputes/{dispute_id}/transition",
        json={
            "status": status,
            "expected_revision": revision,
            "resolution": resolution,
        },
        headers=headers or pilot["headers"]("finance_approver"),
    )


def test_create_and_list(client, db, pilot):
    _, line = pilot["invoice"]()
    created = create_dispute(client, pilot, line)
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["status"] == "open"
    assert body["work_code"] == "EQ-HIRE"
    listed = client.get(
        f"/api/v1/disputes?org_id={pilot['org']}&site_id={pilot['site']}",
        headers=pilot["headers"]("auditor"),
    )
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()] == [body["id"]]


def test_amount_cannot_exceed_the_invoice_line(client, db, pilot):
    _, line = pilot["invoice"]()
    response = create_dispute(client, pilot, line, amount="50000")
    assert response.status_code == 422


def test_ap_analyst_cannot_resolve(client, db, pilot):
    _, line = pilot["invoice"]()
    created = create_dispute(client, pilot, line).json()
    review = transition(
        client,
        pilot,
        created["id"],
        "under_review",
        1,
        headers=pilot["headers"]("ap_analyst"),
    )
    assert review.status_code == 200, review.text
    denied = transition(
        client,
        pilot,
        created["id"],
        "resolved",
        2,
        headers=pilot["headers"]("ap_analyst"),
    )
    assert denied.status_code == 403, denied.text


def test_finance_resolves_with_a_reason(client, db, pilot):
    _, line = pilot["invoice"]()
    created = create_dispute(client, pilot, line).json()
    transition(client, pilot, created["id"], "under_review", 1)
    resolved = transition(
        client,
        pilot,
        created["id"],
        "resolved",
        2,
        resolution="Contractor evidence accepted for 120 of 160 hours",
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["resolved_at"]
    assert db.get(Dispute, created["id"]).resolution.startswith("Contractor evidence")


def test_resolution_requires_a_reason(client, db, pilot):
    _, line = pilot["invoice"]()
    created = create_dispute(client, pilot, line).json()
    transition(client, pilot, created["id"], "under_review", 1)
    missing = transition(client, pilot, created["id"], "resolved", 2)
    assert missing.status_code == 422


def test_invalid_transition_is_rejected(client, db, pilot):
    _, line = pilot["invoice"]()
    created = create_dispute(client, pilot, line).json()
    response = transition(client, pilot, created["id"], "resolved", 1)
    assert response.status_code == 409


def test_stale_revision_is_rejected(client, db, pilot):
    _, line = pilot["invoice"]()
    created = create_dispute(client, pilot, line).json()
    response = transition(client, pilot, created["id"], "under_review", 99)
    assert response.status_code == 409


def test_outsider_cannot_create(client, db, pilot):
    _, line = pilot["invoice"]()
    response = create_dispute(client, pilot, line, headers=pilot["headers"]("outsider"))
    assert response.status_code == 403


def test_dispute_events_are_audited(client, db, pilot):
    _, line = pilot["invoice"]()
    created = create_dispute(client, pilot, line).json()
    transition(client, pilot, created["id"], "under_review", 1)
    actions = {
        event.action
        for event in db.query(AuditEvent).filter_by(entity_id=created["id"])
    }
    assert actions == {"dispute.opened", "dispute.under_review"}


def test_bundle_is_complete_and_deterministic(client, db, pilot):
    invoice, line = pilot["invoice"]()
    pilot["evidence"]()
    run_invoice(client, pilot, invoice)
    created = create_dispute(client, pilot, line).json()
    headers = pilot["headers"]("auditor")
    first = client.get(f"/api/v1/disputes/{created['id']}/bundle", headers=headers)
    assert first.status_code == 200, first.text
    body = json.loads(first.text)
    assert body["content_hash"] == first.headers["X-Bundle-SHA256"]
    claimed = body.pop("content_hash")
    assert body["bundle_version"] == "1.1"
    assert body["content_hash_alg"] == "sha256-jcs"
    assert hashlib.sha256(canonical_payload(body).encode()).hexdigest() == claimed
    assert body["dispute"]["id"] == created["id"]
    assert body["invoice_line"]["id"] == line.id
    assert body["work_records"]
    assert body["reconciliation_runs"]
    assert {"dispute.opened"} <= {event["action"] for event in body["audit_events"]}
    second = client.get(f"/api/v1/disputes/{created['id']}/bundle", headers=headers)
    assert json.loads(second.text)["content_hash"] == claimed


def test_bundle_is_denied_for_an_outsider(client, db, pilot):
    _, line = pilot["invoice"]()
    created = create_dispute(client, pilot, line).json()
    response = client.get(
        f"/api/v1/disputes/{created['id']}/bundle",
        headers=pilot["headers"]("outsider"),
    )
    assert response.status_code == 403
