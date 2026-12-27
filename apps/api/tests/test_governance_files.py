"""Governance attachments, notifications, approval policy and export tests."""

import hashlib

import pytest

from app.models import GovernanceAttachment
from app.quarantine import INFECTED, DocumentQuarantined, ScanVerdict
from app.storage import LocalStorage


@pytest.fixture(autouse=True)
def storage_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "app.routers.governance.get_storage",
        lambda: LocalStorage(tmp_path / "files"),
    )
    return tmp_path


def create_clarification(client, pilot):
    response = client.post(
        "/api/v1/clarification-requests",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "subject": "Weekend rate basis",
            "category": "rate_or_unit",
            "question": "Does the weekend rate include standby?",
        },
        headers=pilot["headers"]("operations_verifier"),
    )
    assert response.status_code == 200, response.text
    return response.json()


def transition(client, pilot, path, row_id, status, revision, role, **extra):
    return client.post(
        f"/api/v1/{path}/{row_id}/transition",
        json={"status": status, "expected_revision": revision, **extra},
        headers=pilot["headers"](role),
    )


def assigned_clarification(client, pilot):
    row = create_clarification(client, pilot)
    submitted = transition(
        client,
        pilot,
        "clarification-requests",
        row["id"],
        "submitted",
        1,
        "operations_verifier",
    ).json()
    assigned = transition(
        client,
        pilot,
        "clarification-requests",
        row["id"],
        "assigned",
        submitted["revision"],
        "contract_preparer",
        assigned_to_id=pilot["users"]["ap_analyst"],
    )
    assert assigned.status_code == 200, assigned.text
    return assigned.json()


def test_attachment_upload_scan_record_and_download(client, db, pilot):
    row = assigned_clarification(client, pilot)
    uploaded = client.post(
        f"/api/v1/governance/clarification_requests/{row['id']}/attachments",
        files={"file": ("note.txt", b"source note", "text/plain")},
        data={"category": "response"},
        headers=pilot["headers"]("operations_verifier"),
    )
    assert uploaded.status_code == 200, uploaded.text
    body = uploaded.json()
    assert body["scan_status"] == "not-applicable"
    assert body["sha256"] == hashlib.sha256(b"source note").hexdigest()

    listed = client.get(
        f"/api/v1/governance/clarification_requests/{row['id']}/attachments",
        headers=pilot["headers"]("auditor"),
    )
    assert listed.status_code == 200, listed.text
    assert [item["id"] for item in listed.json()] == [body["id"]]

    downloaded = client.get(
        f"/api/v1/governance/attachments/{body['id']}/download",
        headers=pilot["headers"]("auditor"),
    )
    assert downloaded.status_code == 200, downloaded.text
    assert downloaded.content == b"source note"
    assert hashlib.sha256(downloaded.content).hexdigest() == body["sha256"]
    assert "sha-256=:" in downloaded.headers["Content-Digest"]


def test_infected_and_unsupported_attachments_are_refused(
    client, db, pilot, monkeypatch
):
    row = assigned_clarification(client, pilot)

    def infected(filename, data):
        raise DocumentQuarantined(
            ScanVerdict(
                INFECTED, "test-engine", "Malware signature found", "Test.Signature"
            )
        )

    monkeypatch.setattr("app.routers.governance.clearance", infected)
    refused = client.post(
        f"/api/v1/governance/clarification_requests/{row['id']}/attachments",
        files={"file": ("evil.pdf", b"%PDF fake", "application/pdf")},
        headers=pilot["headers"]("operations_verifier"),
    )
    assert refused.status_code == 422
    assert db.query(GovernanceAttachment).count() == 0

    unsupported = client.post(
        f"/api/v1/governance/clarification_requests/{row['id']}/attachments",
        files={"file": ("tool.exe", b"MZ", "application/octet-stream")},
        headers=pilot["headers"]("operations_verifier"),
    )
    assert unsupported.status_code == 422
    assert db.query(GovernanceAttachment).count() == 0


def test_clarification_notifications_and_read_state(client, db, pilot):
    row = assigned_clarification(client, pilot)
    assignee_inbox = client.get(
        "/api/v1/notifications",
        params={"org_id": pilot["org"], "site_id": pilot["site"]},
        headers=pilot["headers"]("ap_analyst"),
    )
    assert assignee_inbox.status_code == 200, assignee_inbox.text
    assert any(
        item["kind"] == "clarification_assigned" for item in assignee_inbox.json()
    )

    responded = transition(
        client,
        pilot,
        "clarification-requests",
        row["id"],
        "response_received",
        row["revision"],
        "ap_analyst",
        response="Standby is excluded from the weekend rate",
    )
    assert responded.status_code == 200, responded.text

    requester_inbox = client.get(
        "/api/v1/notifications",
        params={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "unread_only": True,
        },
        headers=pilot["headers"]("operations_verifier"),
    ).json()
    unread = next(
        item for item in requester_inbox if item["kind"] == "clarification_response"
    )
    read = client.post(
        f"/api/v1/notifications/{unread['id']}/read",
        headers=pilot["headers"]("operations_verifier"),
    )
    assert read.status_code == 200, read.text
    assert read.json()["read_at"]
    count = client.get(
        "/api/v1/notifications/unread-count",
        params={"org_id": pilot["org"], "site_id": pilot["site"]},
        headers=pilot["headers"]("operations_verifier"),
    )
    assert count.json()["count"] == 0
    foreign_read = client.post(
        f"/api/v1/notifications/{unread['id']}/read",
        headers=pilot["headers"]("ap_analyst"),
    )
    assert foreign_read.status_code == 404


def test_senior_approval_policy_and_governance_export(client, db, pilot):
    policy = client.put(
        "/api/v1/governance/approval-policy",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "change_threshold_amount": "1000",
            "threshold_currency": "USD",
            "senior_approval_required_above_threshold": True,
        },
        headers=pilot["headers"]("tenant_admin"),
    )
    assert policy.status_code == 200, policy.text
    assert policy.json()["exists"] is True

    created = client.post(
        "/api/v1/change-requests",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "contract_id": pilot["contract"].id,
            "title": "Weekend drilling expansion",
            "current_state": "Weekday drilling only",
            "proposed_change": "Add weekend shifts",
            "reason": "Recover programme delay",
            "cost_impact_amount": "5000",
            "cost_currency": "USD",
        },
        headers=pilot["headers"]("contract_preparer"),
    )
    assert created.status_code == 200, created.text
    row = created.json()
    revision = row["revision"]
    for status in (
        "submitted",
        "completeness_check",
        "technical_commercial_review",
        "approval_pending",
    ):
        response = transition(
            client,
            pilot,
            "change-requests",
            row["id"],
            status,
            revision,
            "contract_preparer",
        )
        assert response.status_code == 200, (status, response.text)
        revision = response.json()["revision"]

    denied = transition(
        client,
        pilot,
        "change-requests",
        row["id"],
        "approved",
        revision,
        "contract_approver",
        decision_notes="Within my ordinary authority",
    )
    assert denied.status_code == 403, denied.text
    approved = transition(
        client,
        pilot,
        "change-requests",
        row["id"],
        "approved",
        revision,
        "finance_approver",
        decision_notes="Senior approval within configured threshold policy",
    )
    assert approved.status_code == 200, approved.text

    exported = client.get(
        "/api/v1/governance/export",
        params={"org_id": pilot["org"], "site_id": pilot["site"], "format": "json"},
        headers=pilot["headers"]("auditor"),
    )
    assert exported.status_code == 200, exported.text
    body = exported.json()
    assert body["approval_policy"]["senior_approval_required_above_threshold"] is True
    assert [item["id"] for item in body["change_requests"]] == [row["id"]]

    searched = client.get(
        "/api/v1/change-requests",
        params={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "q": "Weekend drilling",
        },
        headers=pilot["headers"]("auditor"),
    )
    assert [item["id"] for item in searched.json()] == [row["id"]]
