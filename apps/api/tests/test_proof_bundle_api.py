"""A real persisted approval produces a verifiable proof bundle."""

import json
from decimal import Decimal

from cryptography.hazmat.primitives import serialization
from test_persistence import approve, run_invoice

from app.jws import b64url_decode, verify_jws
from app.merkle import verify_inclusion
from app.models import Approval, UserSigningKey
from app.services.audit_log import audit_leaf, ordered_events


def _signer_public_key(db, approval_id):
    approval = db.get(Approval, approval_id)
    signer = db.get(UserSigningKey, approval.signer_key_id)
    return serialization.load_pem_public_key(signer.public_key_pem.encode())


def _decided_run(client, pilot):
    invoice, line = pilot["invoice"]()
    pilot["evidence"]()
    run = run_invoice(client, pilot, invoice).json()
    approval = approve(client, pilot, run, line, "30000").json()
    return run, line, approval


def test_approval_proof_bundle_verifies(client, db, pilot):
    run, _line, approval = _decided_run(client, pilot)
    response = client.get(
        f"/api/v1/approvals/{approval['id']}/proof-bundle",
        headers=pilot["headers"]("auditor"),
    )
    assert response.status_code == 200, response.text
    bundle = response.json()
    assert bundle["bundle_version"] == "1.0"

    public_key = _signer_public_key(db, approval["id"])
    payload = json.loads(verify_jws(bundle["signature"], public_key))
    assert payload == bundle["payload"]
    statement = json.loads(verify_jws(bundle["proof"]["checkpoint"], public_key))
    assert verify_inclusion(
        b64url_decode(bundle["proof"]["leaf"]),
        bundle["proof"]["leaf_index"],
        statement["tree_size"],
        [b64url_decode(node) for node in bundle["proof"]["audit_path"]],
        b64url_decode(statement["root_hash"]),
    )

    calculation = bundle["payload"]["calculation"]
    assert Decimal(calculation["approved_amount"]) == Decimal(30000)
    assert Decimal(calculation["supported_amount"]) == Decimal(34800)
    assert Decimal(calculation["quantified_variance"]) == Decimal(5200)
    assert bundle["payload"]["contract"]["contract_version_id"] == pilot["cv"].id
    assert Decimal(bundle["payload"]["evidence"]["verified_quantity"]) == Decimal(145)

    events = ordered_events(db, pilot["org"], pilot["site"])
    decision_event = events[bundle["proof"]["leaf_index"]]
    assert decision_event.action == "line.approved"
    assert audit_leaf(decision_event) == b64url_decode(bundle["proof"]["leaf"])
    assert bundle["payload"]["decision"]["run_id"] == run["id"]
    authorization = bundle["payload"]["decision"]["authorization"]
    assert authorization["included"] is True
    assert authorization["actor_role"] == "finance_approver"
    assert "finance_approver" in authorization["effective_roles"]
    assert authorization["source_event_id"] == decision_event.id
    assert authorization["relied_on"]["scope"] == "site"
    assert authorization["relied_on"]["site_id"] == pilot["site"]
    assert (
        authorization["relied_on"]["grant_id"]
        == authorization["matching_grants"][0]["grant_id"]
    )


def test_grant_order_is_total():
    from types import SimpleNamespace

    from app.services.access import authorization_grants

    user = SimpleNamespace(
        _memberships=[
            {
                "id": "grant-b",
                "org_id": "o",
                "site_id": "s",
                "role": "finance_approver",
            },
            {
                "id": "grant-c",
                "org_id": "o",
                "site_id": None,
                "role": "finance_approver",
            },
            {
                "id": "grant-a",
                "org_id": "o",
                "site_id": "s",
                "role": "finance_approver",
            },
        ]
    )
    grants = authorization_grants(user, "o", "s", "finance_approver")
    assert [grant["grant_id"] for grant in grants] == [
        "grant-a",
        "grant-b",
        "grant-c",
    ]
    # The total order is independent of the database query order.
    shuffled = SimpleNamespace(_memberships=list(reversed(user._memberships)))
    assert authorization_grants(shuffled, "o", "s", "finance_approver") == grants


def test_relied_on_prefers_the_site_scoped_grant(client, db, pilot):
    from app.models import Membership

    db.add(
        Membership(
            user_id=pilot["users"]["finance_approver"],
            org_id=pilot["org"],
            site_id=None,
            role="finance_approver",
        )
    )
    db.flush()
    _, _, approval = _decided_run(client, pilot)
    bundle = client.get(
        f"/api/v1/approvals/{approval['id']}/proof-bundle",
        headers=pilot["headers"]("auditor"),
    ).json()
    authorization = bundle["payload"]["decision"]["authorization"]
    assert authorization["relied_on"]["scope"] == "site"
    assert len(authorization["matching_grants"]) == 2


def test_proof_bundle_is_scoped_and_requires_auth(client, db, pilot):
    _, _, approval = _decided_run(client, pilot)
    path = f"/api/v1/approvals/{approval['id']}/proof-bundle"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=pilot["headers"]("outsider")).status_code == 403
