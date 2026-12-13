"""Merkle checkpoints and proofs over the append-only audit log.

The audit table is append-only by convention and database grants, but a
row that is silently edited or deleted leaves no trace in a plain list.
This module turns the tenant's audit events into an RFC 9162 Merkle log:

* each event is one leaf, serialized with RFC 8785 so the bytes are
  reproducible by any JCS implementation,
* a checkpoint states the tree size and root hash and is signed as a
  JWS (RFC 7515), so a later recomputation either matches or exposes
  tampering,
* inclusion proofs show one event is in a pinned tree, and consistency
  proofs show a pinned tree is a prefix of the current one.

The leaf order is ``(created_at, id)`` ascending. That order is a
contract: a verifier must apply it to the same rows. A row inserted with
a backdated timestamp changes the prefix and fails consistency, which is
the detection working, not a false alarm.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.attestation import canonical_payload
from app.jws import b64url
from app.merkle import consistency_proof, inclusion_path, merkle_tree_hash
from app.models import AuditEvent

LEAF_SCHEMA_VERSION = 1


def _timestamp(value: datetime | None) -> str | None:
    if value is None:
        return None
    return (
        value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
    )


def audit_leaf_object(event: AuditEvent) -> dict:
    """The versioned JSON object a leaf commits to."""
    return {
        "created_at": _timestamp(event.created_at),
        "action": event.action,
        "actor_id": event.actor_id,
        "entity_id": event.entity_id,
        "entity_type": event.entity_type,
        "id": event.id,
        "new_value": event.new_value,
        "old_value": event.old_value,
        "org_id": event.org_id,
        "request_id": event.request_id,
        "site_id": event.site_id,
        "v": LEAF_SCHEMA_VERSION,
    }


def audit_leaf(event: AuditEvent) -> bytes:
    """Canonical leaf bytes (RFC 8785 JSON, UTF-8)."""
    return canonical_payload(audit_leaf_object(event)).encode("utf-8")


def log_origin(org_id: str, site_id: str) -> str:
    return f"mineassure/audit/{org_id}/{site_id}"


def ordered_events(db: Session, org_id: str, site_id: str) -> list[AuditEvent]:
    return (
        db.query(AuditEvent)
        .filter_by(org_id=org_id, site_id=site_id)
        .order_by(AuditEvent.created_at.asc(), AuditEvent.id.asc())
        .all()
    )


def event_leaves(events: list[AuditEvent]) -> list[bytes]:
    return [audit_leaf(event) for event in events]


def root_of(leaves: list[bytes]) -> bytes:
    return merkle_tree_hash(leaves)


def checkpoint_statement(
    origin: str, leaves: list[bytes], timestamp: datetime | None = None
) -> dict:
    """The JCS object a checkpoint signature covers."""
    moment = (timestamp or datetime.now(UTC)).astimezone(UTC)
    return {
        "origin": origin,
        "tree_size": len(leaves),
        "root_hash": b64url(root_of(leaves)),
        "hash_alg": "SHA-256",
        "leaf_alg": "RFC9162-SHA256",
        "leaf_encoding": "RFC8785",
        "timestamp": _timestamp(moment),
    }


def inclusion(leaves: list[bytes], index: int) -> dict:
    return {
        "leaf_index": index,
        "audit_path": [b64url(node) for node in inclusion_path(index, leaves)],
        "root_hash": b64url(root_of(leaves)),
        "tree_size": len(leaves),
    }


def consistency(first_size: int, leaves: list[bytes]) -> dict:
    proof = consistency_proof(first_size, leaves)
    return {
        "first_size": first_size,
        "first_root": b64url(root_of(leaves[:first_size])),
        "second_size": len(leaves),
        "second_root": b64url(root_of(leaves)),
        "proof": [b64url(node) for node in proof],
    }
