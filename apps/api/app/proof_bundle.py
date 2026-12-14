"""Portable proof bundle assembly, version 1.0.

A bundle freezes one assurance decision together with the evidence and
arithmetic behind it, and proves the decision is a leaf of a Merkle log
whose root was signed. Anyone can verify it without trusting, or even
importing, MineAssure, because the verifier is a separate dependency
free JavaScript program in ``packages/proof-bundle``.

The bundle proves internal consistency and authorship by a key. It does
not prove that the evidence is true, that the approver held the role they
claimed, or that the contract was legally effective. The specification
states that boundary and the verifier repeats it in its output.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from cryptography.hazmat.primitives.asymmetric.ec import EllipticCurvePrivateKey

from app.attestation import canonical_payload
from app.jws import b64url, public_jwk, sign_jws, thumbprint
from app.merkle import inclusion_path, merkle_tree_hash

BUNDLE_VERSION = "1.0"
CHECKPOINT_MAX_AGE_SECONDS = 300


def iso_timestamp(value: datetime) -> str:
    # Millisecond precision, because JavaScript date parsers are not
    # required to accept longer fractional seconds.
    return (
        value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    )


def audit_leaf_bytes(record: dict) -> bytes:
    """RFC 8785 canonical bytes of one audit log record."""
    return canonical_payload(record).encode("utf-8")


@dataclass(frozen=True)
class BuiltBundle:
    bundle: dict
    payload_bytes: bytes
    checkpoint_statement: dict


def checkpoint_statement(origin: str, leaves: list[bytes], timestamp: datetime) -> dict:
    return {
        "origin": origin,
        "tree_size": len(leaves),
        "root_hash": b64url(merkle_tree_hash(leaves)),
        "hash_alg": "SHA-256",
        "leaf_alg": "RFC9162-SHA256",
        "leaf_encoding": "RFC8785",
        "timestamp": iso_timestamp(timestamp),
    }


def build_proof_bundle(
    *,
    payload: dict,
    audit_entries: list[dict],
    decision_index: int,
    private_key: EllipticCurvePrivateKey,
    origin: str,
    checkpoint_time: datetime | None = None,
) -> BuiltBundle:
    """Sign a payload and attach an inclusion proof for one audit leaf.

    ``audit_entries`` is the ordered log the decision event lives in. The
    signed checkpoint is over the whole log at ``checkpoint_time``, and
    the inclusion path proves entry ``decision_index`` is in it. The
    payload is signed separately, so a verifier checks both that the
    displayed numbers are the signed ones and that the decision is in the
    signed log.
    """
    if not 0 <= decision_index < len(audit_entries):
        raise ValueError("decision_index is outside the audit log")
    leaves = [audit_leaf_bytes(entry) for entry in audit_entries]
    moment = checkpoint_time or datetime.now(UTC)
    statement = checkpoint_statement(origin, leaves, moment)

    public_key = private_key.public_key()
    jwk = public_jwk(public_key)
    kid = thumbprint(jwk)

    checkpoint = sign_jws(
        canonical_payload(statement).encode("utf-8"), private_key, kid
    )
    payload_bytes = canonical_payload(payload).encode("utf-8")
    signature = sign_jws(payload_bytes, private_key, kid)

    bundle = {
        "bundle_version": BUNDLE_VERSION,
        "signer": {"jwk": jwk, "kid": kid},
        "payload": payload,
        "signature": signature,
        "proof": {
            "checkpoint": checkpoint,
            "leaf": b64url(leaves[decision_index]),
            "leaf_index": decision_index,
            "audit_path": [
                b64url(node) for node in inclusion_path(decision_index, leaves)
            ],
        },
    }
    return BuiltBundle(bundle, payload_bytes, statement)
