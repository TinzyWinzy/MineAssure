"""Audit-log Merkle checkpoints: leaf determinism and API proofs."""

import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.attestation import canonical_payload
from app.jws import b64url_decode, verify_jws
from app.merkle import merkle_tree_hash, verify_consistency, verify_inclusion
from app.models import AuditEvent
from app.services.audit_log import audit_leaf, log_origin, ordered_events


def _event(org, site, actor, i, when):
    return AuditEvent(
        id=f"test-{uuid4().hex}",
        org_id=org,
        site_id=site,
        actor_id=actor,
        action=f"test.action.{i}",
        entity_type="test",
        entity_id=f"entity-{i}",
        old_value=None,
        new_value=json.dumps({"i": i}),
        request_id=f"req-{i}",
        created_at=when,
    )


def _seed(db, pilot, count=5):
    base = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    events = [
        _event(
            pilot["org"],
            pilot["site"],
            pilot["users"]["ap_analyst"],
            i,
            base + timedelta(seconds=i),
        )
        for i in range(count)
    ]
    db.add_all(events)
    db.flush()
    return events


def test_leaf_is_deterministic_and_field_sensitive(pilot):
    event = _event(
        pilot["org"], pilot["site"], "u", 1, datetime(2026, 12, 1, tzinfo=UTC)
    )
    first = audit_leaf(event)
    assert first == audit_leaf(event)
    assert first == canonical_payload(json.loads(first)).encode()
    event.new_value = '{"i": 99}'
    assert audit_leaf(event) != first


def test_ordering_is_created_at_then_id(db, pilot):
    events = _seed(db, pilot, 3)
    ordered = ordered_events(db, pilot["org"], pilot["site"])
    assert [e.id for e in ordered] == [e.id for e in events]


def test_checkpoint_inclusion_and_consistency(client, db, pilot):
    events = _seed(db, pilot, 5)
    params = {"org_id": pilot["org"], "site_id": pilot["site"]}
    headers = pilot["headers"]("auditor")

    checkpoint = client.get(
        "/api/v1/audit/checkpoint", params=params, headers=headers
    ).json()
    leaves = [audit_leaf(e) for e in events]
    root = merkle_tree_hash(leaves)
    assert checkpoint["tree_size"] == 5
    assert b64url_decode(checkpoint["root_hash"]) == root
    assert checkpoint["origin"] == log_origin(pilot["org"], pilot["site"])

    inclusion = client.get(
        "/api/v1/audit/inclusion-proof",
        params={**params, "event_id": events[2].id},
        headers=headers,
    ).json()
    assert verify_inclusion(
        b64url_decode(inclusion["leaf"]),
        inclusion["leaf_index"],
        inclusion["tree_size"],
        [b64url_decode(p) for p in inclusion["audit_path"]],
        b64url_decode(inclusion["root_hash"]),
    )

    consistency = client.get(
        "/api/v1/audit/consistency-proof",
        params={**params, "first_size": 3},
        headers=headers,
    ).json()
    assert consistency["second_size"] == 5
    assert verify_consistency(
        3,
        b64url_decode(consistency["first_root"]),
        5,
        b64url_decode(consistency["second_root"]),
        [b64url_decode(p) for p in consistency["proof"]],
    )


def test_signed_checkpoint_is_jws_verifiable_through_jwks(client, db, pilot):
    _seed(db, pilot, 4)
    params = {"org_id": pilot["org"], "site_id": pilot["site"]}
    auditor = pilot["users"]["auditor"]

    denied = client.post(
        "/api/v1/audit/checkpoint",
        params=params,
        headers=pilot["headers"]("ap_analyst"),
    )
    assert denied.status_code == 403

    signed = client.post(
        "/api/v1/audit/checkpoint", params=params, headers=pilot["headers"]("auditor")
    )
    assert signed.status_code == 200, signed.text
    body = signed.json()
    assert body["statement"]["tree_size"] == 4

    jwks = client.get(f"/api/v1/signing/keys/{auditor}/jwks")
    assert jwks.status_code == 200
    jwk = next(k for k in jwks.json()["keys"] if k["kid"] == body["kid"])

    from cryptography.hazmat.primitives.asymmetric.ec import (
        SECP256R1,
        EllipticCurvePublicNumbers,
    )

    public_key = EllipticCurvePublicNumbers(
        int.from_bytes(b64url_decode(jwk["x"]), "big"),
        int.from_bytes(b64url_decode(jwk["y"]), "big"),
        SECP256R1(),
    ).public_key()
    payload = json.loads(verify_jws(body["checkpoint"], public_key))
    assert payload == body["statement"]

    # The checkpoint itself is appended to the log for the next checkpoint.
    assert (
        db.query(AuditEvent)
        .filter_by(
            org_id=pilot["org"], site_id=pilot["site"], action="audit.checkpoint"
        )
        .count()
        == 1
    )
