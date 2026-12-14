"""Proof bundle generation, signatures, inclusion and tamper detection."""

import json
from datetime import UTC, datetime

import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app.jws import b64url_decode, verify_jws
from app.merkle import verify_inclusion
from app.proof_bundle import BUNDLE_VERSION, audit_leaf_bytes, build_proof_bundle

CHECKPOINT = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)


def entries(count=7):
    return [
        {"v": 1, "id": f"event-{i}", "action": f"action.{i}", "new_value": str(i)}
        for i in range(count)
    ]


def payload():
    return {
        "calculation": {
            "invoiced_amount": "40000.00",
            "supported_amount": "34800.00",
            "unverified_amount": "0.00",
            "quantified_variance": "5200.00",
            "approved_amount": "30000.00",
        },
        "decision": {"decision": "approved", "amount": "30000.00"},
    }


def build(index=3, log=None):
    key = ec.generate_private_key(ec.SECP256R1())
    log = log or entries()
    built = build_proof_bundle(
        payload=payload(),
        audit_entries=log,
        decision_index=index,
        private_key=key,
        origin="mineassure/audit/org-demo/site-1",
        checkpoint_time=CHECKPOINT,
    )
    return key, log, built


def test_signatures_and_inclusion_verify():
    key, log, built = build()
    bundle = built.bundle
    assert bundle["bundle_version"] == BUNDLE_VERSION
    assert (
        json.loads(verify_jws(bundle["signature"], key.public_key()))
        == (bundle["payload"])
    )
    statement = json.loads(verify_jws(bundle["proof"]["checkpoint"], key.public_key()))
    assert statement == built.checkpoint_statement
    assert statement["tree_size"] == len(log)
    assert verify_inclusion(
        b64url_decode(bundle["proof"]["leaf"]),
        bundle["proof"]["leaf_index"],
        statement["tree_size"],
        [b64url_decode(node) for node in bundle["proof"]["audit_path"]],
        b64url_decode(statement["root_hash"]),
    )


def test_checkpoint_statement_is_deterministic_for_a_time():
    _, log, _ = build()
    key = ec.generate_private_key(ec.SECP256R1())
    first = build_proof_bundle(
        payload=payload(),
        audit_entries=log,
        decision_index=2,
        private_key=key,
        origin="o",
        checkpoint_time=CHECKPOINT,
    ).checkpoint_statement
    second = build_proof_bundle(
        payload=payload(),
        audit_entries=log,
        decision_index=5,
        private_key=key,
        origin="o",
        checkpoint_time=CHECKPOINT,
    ).checkpoint_statement
    assert first == second


def test_tampered_payload_is_not_the_signed_payload():
    key, _, built = build()
    decoded = json.loads(verify_jws(built.bundle["signature"], key.public_key()))
    decoded["calculation"]["approved_amount"] = "31000.00"
    assert decoded != built.bundle["payload"]


def test_mutated_leaf_fails_inclusion():
    _, log, built = build()
    statement = built.checkpoint_statement
    leaves = [audit_leaf_bytes(entry) for entry in log]
    leaves[3] = leaves[3] + b" "
    assert not verify_inclusion(
        leaves[3],
        3,
        statement["tree_size"],
        [b64url_decode(node) for node in built.bundle["proof"]["audit_path"]],
        b64url_decode(statement["root_hash"]),
    )


def test_decision_index_must_be_in_the_log():
    with pytest.raises(ValueError):
        build(index=7)
