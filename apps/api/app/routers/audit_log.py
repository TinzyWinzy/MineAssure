"""Audit-log checkpoints and Merkle proofs (RFC 9162 over RFC 8785 leaves).

Read endpoints are pure: they return roots and proofs for a requested
tree size, which a verifier checks against a checkpoint they already
pinned. Only the POST endpoint signs and records a new checkpoint, so a
GET never creates a signing key as a side effect.
"""

from __future__ import annotations

from cryptography.hazmat.primitives import serialization
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.attestation import canonical_payload
from app.auth import get_current_user
from app.crypto_sign import load_private_key
from app.db import get_db
from app.jcs import dumps as jcs_dumps
from app.jws import b64url, public_jwk, sign_jws, thumbprint
from app.models import AuditEvent
from app.services.access import request_id_context, scope
from app.services.audit_log import (
    checkpoint_statement,
    consistency,
    event_leaves,
    inclusion,
    log_origin,
    ordered_events,
)
from app.services.signing import get_or_create_user_key

router = APIRouter(prefix="/audit", tags=["audit-log"])


def _leaves_at(db: Session, org_id: str, site_id: str, tree_size: int | None):
    events = ordered_events(db, org_id, site_id)
    if tree_size is not None:
        if tree_size < 1 or tree_size > len(events):
            raise HTTPException(422, "tree_size is outside the current audit log")
        events = events[:tree_size]
    return events, event_leaves(events)


@router.post("/checkpoint")
def sign_checkpoint(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Sign the current audit root and append it as an audit event.

    The checkpoint event is appended after the tree is measured, so its
    ``tree_size`` is the prefix that existed before it. The next
    checkpoint includes it, which chains checkpoints together.
    """
    scope(db, user, org_id, site_id, "tenant_admin", "auditor")
    events = ordered_events(db, org_id, site_id)
    leaves = event_leaves(events)
    origin = log_origin(org_id, site_id)
    statement = checkpoint_statement(origin, leaves)

    key = get_or_create_user_key(db, user.id)
    private_key = load_private_key(key.encrypted_private_key)
    token = sign_jws(canonical_payload(statement).encode("utf-8"), private_key)

    public_key = serialization.load_pem_public_key(key.public_key_pem.encode("ascii"))
    kid = thumbprint(public_jwk(public_key))

    db.add(
        AuditEvent(
            org_id=org_id,
            site_id=site_id,
            actor_id=user.id,
            action="audit.checkpoint",
            entity_type="audit_log",
            entity_id=origin,
            new_value=jcs_dumps(
                {
                    "checkpoint": token,
                    "kid": kid,
                    "root_hash": statement["root_hash"],
                    "tree_size": statement["tree_size"],
                }
            ),
            request_id=request_id_context.get(),
        )
    )
    db.commit()
    return {
        "statement": statement,
        "checkpoint": token,
        "kid": kid,
        "signer_key_id": key.id,
        "signer_user_id": user.id,
    }


@router.get("/checkpoint")
def read_checkpoint(
    org_id: str,
    site_id: str,
    tree_size: int | None = Query(None, ge=1),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Unsigned statement of the current (or historical) audit root."""
    scope(db, user, org_id, site_id)
    _, leaves = _leaves_at(db, org_id, site_id, tree_size)
    return checkpoint_statement(log_origin(org_id, site_id), leaves)


@router.get("/inclusion-proof")
def inclusion_proof(
    org_id: str,
    site_id: str,
    event_id: str,
    tree_size: int | None = Query(None, ge=1),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Prove one audit event is a leaf of the tree with the given root."""
    scope(db, user, org_id, site_id)
    events, leaves = _leaves_at(db, org_id, site_id, tree_size)
    index = next((i for i, event in enumerate(events) if event.id == event_id), None)
    if index is None:
        raise HTTPException(404, "Audit event not found in that tree")
    leaf = leaves[index]
    return {
        "origin": log_origin(org_id, site_id),
        "event_id": event_id,
        "leaf": b64url(leaf),
        "leaf_schema": "RFC8785",
        **inclusion(leaves, index),
    }


@router.get("/consistency-proof")
def consistency_evidence(
    org_id: str,
    site_id: str,
    first_size: int = Query(..., ge=1),
    second_size: int | None = Query(None, ge=2),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Prove the tree at first_size is a prefix of the tree at second_size."""
    scope(db, user, org_id, site_id)
    events = ordered_events(db, org_id, site_id)
    second = second_size or len(events)
    if not 1 < second <= len(events) or first_size >= second:
        raise HTTPException(422, "Require 1 <= first_size < second_size <= log size")
    return {
        "origin": log_origin(org_id, site_id),
        **consistency(first_size, event_leaves(events)[:second]),
    }
