"""Reversal workflow tests, dual control, bounds and compensating export."""

from app.auth import create_access_token, hash_password
from app.models import (
    AuditEvent,
    ExportBatch,
    ExportLine,
    Invoice,
    Membership,
    Reversal,
    User,
)


def finance_user(db, pilot, name):
    uid = pilot["id"](name)
    db.add(
        User(id=uid, email=f"{uid}@demo.local", hashed_password=hash_password("demo"))
    )
    db.flush()
    db.add(
        Membership(
            user_id=uid,
            org_id=pilot["org"],
            site_id=pilot["site"],
            role="finance_approver",
        )
    )
    db.flush()
    return uid, {"Authorization": f"Bearer {create_access_token(uid, [])}"}


def approved_run(client, pilot):
    invoice, line = pilot["invoice"]()
    pilot["evidence"]()
    run = client.post(
        "/api/v1/reconciliation/runs",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "invoice_id": invoice.id,
        },
        headers=pilot["headers"](),
    ).json()
    approval = client.post(
        "/api/v1/approvals",
        json={
            "run_id": run["id"],
            "invoice_line_id": line.id,
            "decision": "approved",
            "amount": "34800",
            "reason": "Independent financial review of synthetic pilot evidence",
            "run_version": run["version"],
        },
        headers=pilot["headers"]("finance_approver"),
    )
    assert approval.status_code == 200, approval.text
    export = client.post(
        "/api/v1/exports",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "run_id": run["id"],
            "idempotency_key": pilot["id"]("export"),
        },
        headers=pilot["headers"]("finance_approver"),
    )
    assert export.status_code == 200, export.text
    return invoice, line, run, approval.json(), export.json()


def request_reversal(client, headers, approval_id, amount="100"):
    return client.post(
        "/api/v1/reversals",
        json={
            "approval_id": approval_id,
            "amount": amount,
            "reason": "Correcting a duplicated approval",
        },
        headers=headers,
    )


def decide_reversal(client, headers, reversal_id, decision="approved"):
    return client.post(
        f"/api/v1/reversals/{reversal_id}/decide",
        json={"decision": decision, "reason": "Reviewed against the original evidence"},
        headers=headers,
    )


def test_original_approver_cannot_request_reversal(client, db, pilot):
    _, _, _, approval, _ = approved_run(client, pilot)
    response = request_reversal(
        client, pilot["headers"]("finance_approver"), approval["id"]
    )
    assert response.status_code == 403, response.text


def test_reversal_above_approval_is_denied(client, db, pilot):
    _, _, _, approval, _ = approved_run(client, pilot)
    _, headers = finance_user(db, pilot, "finance-2")
    response = request_reversal(client, headers, approval["id"], amount="40000")
    assert response.status_code == 422, response.text


def test_single_finance_actor_can_request_and_decide(client, db, pilot):
    _, _, _, approval, _ = approved_run(client, pilot)
    actor_id, headers = finance_user(db, pilot, "finance-2")
    request = request_reversal(client, headers, approval["id"])
    assert request.status_code == 200, request.text
    decision = decide_reversal(client, headers, request.json()["id"])
    assert decision.status_code == 200, decision.text
    assert decision.json()["status"] == "approved"
    assert decision.json()["decided_by"] == actor_id


def test_original_approver_cannot_decide_a_reversal(client, db, pilot):
    _, _, _, approval, _ = approved_run(client, pilot)
    _, requester = finance_user(db, pilot, "finance-2")
    request = request_reversal(client, requester, approval["id"])
    assert request.status_code == 200, request.text
    decision = decide_reversal(
        client, pilot["headers"]("finance_approver"), request.json()["id"]
    )
    assert decision.status_code == 403, decision.text


def test_valid_reversal_compensates_without_editing_history(client, db, pilot):
    invoice, _, _, approval, export = approved_run(client, pilot)
    _, requester = finance_user(db, pilot, "finance-2")
    decider_id, decider = finance_user(db, pilot, "finance-3")
    request = request_reversal(client, requester, approval["id"], amount="34800")
    assert request.status_code == 200, request.text
    reversal_id = request.json()["id"]
    decision = decide_reversal(client, decider, reversal_id)
    assert decision.status_code == 200, decision.text
    body = decision.json()
    assert body["status"] == "approved"
    assert body["decided_by"] == decider_id
    assert body["compensating_export_id"]

    compensating = db.get(ExportBatch, body["compensating_export_id"])
    assert compensating.status == "reversal"
    assert compensating.run_id is None
    line = db.query(ExportLine).filter_by(export_batch_id=compensating.id).one()
    assert line.amount_minor == -3480000

    original = db.query(ExportBatch).filter_by(id=export["id"]).one()
    original_line = db.query(ExportLine).filter_by(export_batch_id=original.id).one()
    assert original_line.amount_minor == 3480000
    assert original.artifact_hash
    assert db.query(ExportLine).filter_by(export_batch_id=original.id).count() == 1

    assert db.get(Invoice, invoice.id).status == "reversed"
    actions = {
        event.action for event in db.query(AuditEvent).filter_by(entity_id=reversal_id)
    }
    assert actions == {"reversal.requested", "reversal.approved"}


def test_second_active_reversal_is_denied(client, db, pilot):
    _, _, _, approval, _ = approved_run(client, pilot)
    _, requester = finance_user(db, pilot, "finance-2")
    _, other = finance_user(db, pilot, "finance-3")
    first = request_reversal(client, requester, approval["id"])
    assert first.status_code == 200, first.text
    second = request_reversal(client, other, approval["id"])
    assert second.status_code == 409, second.text


def test_rejected_reversal_allows_a_new_request(client, db, pilot):
    _, _, _, approval, _ = approved_run(client, pilot)
    _, requester = finance_user(db, pilot, "finance-2")
    _, decider = finance_user(db, pilot, "finance-3")
    first = request_reversal(client, requester, approval["id"])
    rejected = decide_reversal(client, decider, first.json()["id"], decision="rejected")
    assert rejected.status_code == 200, rejected.text
    second = request_reversal(client, requester, approval["id"])
    assert second.status_code == 200, second.text
    assert db.query(Reversal).filter_by(approval_id=approval["id"]).count() == 2


def test_reversal_requires_finance_role(client, db, pilot):
    _, _, _, approval, _ = approved_run(client, pilot)
    response = request_reversal(client, pilot["headers"]("ap_analyst"), approval["id"])
    assert response.status_code == 403, response.text
