"""Idempotency ledger and transactional outbox helpers (P0-001).

Provides safe retry semantics for mutation endpoints:
- Same org + actor + method + path + Idempotency-Key with equivalent payload
  hash returns the cached original response without duplicating records.
- Same key with a DIFFERENT payload hash fails loudly with HTTP 409.
- Outbox events are inserted inside the SAME transaction as the business write
  so non-critical post-commit notifications/webhooks never crash a committed
  mutation and are never silently lost.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import IdempotencyRecord, OutboxEvent


def request_payload_hash(payload: dict | list | str | None) -> str:
    canonical = json.dumps(
        payload or {}, sort_keys=True, default=str, separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def lookup_idempotency(
    db: Session,
    *,
    org_id: str,
    actor_id: str,
    method: str,
    path: str,
    key: str | None,
    payload_hash: str,
) -> dict | None:
    """Return stored response dict if key matches, raise 409 if payload differs."""
    if not key:
        return None
    cleaned = key.strip()
    if not cleaned:
        return None
    if len(cleaned) > 200:
        raise HTTPException(422, "Idempotency-Key must be 200 characters or fewer")
    existing = (
        db.query(IdempotencyRecord)
        .filter_by(
            org_id=org_id,
            actor_id=actor_id,
            method=method.upper(),
            path=path,
            idempotency_key=cleaned,
        )
        .first()
    )
    if existing is None:
        return None
    if existing.request_hash != payload_hash:
        raise HTTPException(
            409,
            "Idempotency-Key was already used with a different request payload",
        )
    return json.loads(str(existing.response_json))


def store_idempotency(
    db: Session,
    *,
    org_id: str,
    site_id: str | None,
    actor_id: str,
    method: str,
    path: str,
    key: str | None,
    payload_hash: str,
    response: dict,
    status_code: int = 200,
    entity_type: str | None = None,
    entity_id: str | None = None,
) -> None:
    if not key or not key.strip():
        return
    db.add(
        IdempotencyRecord(
            org_id=org_id,
            site_id=site_id,
            actor_id=actor_id,
            method=method.upper(),
            path=path,
            idempotency_key=key.strip(),
            request_hash=payload_hash,
            status_code=status_code,
            response_json=json.dumps(response, sort_keys=True, default=str),
            entity_type=entity_type,
            entity_id=entity_id,
        )
    )


def commit_idempotent(
    db: Session,
    *,
    org_id: str,
    actor_id: str,
    method: str,
    path: str,
    key: str | None,
    payload_hash: str,
) -> dict | None:
    """Commit the transaction, replaying the winner on an idempotency race.

    Two identical concurrent requests can both pass :func:`lookup_idempotency`
    before either commits. The ledger's unique constraint lets exactly one
    win; the loser gets an IntegrityError at commit. Roll back its duplicate
    business writes and return the winner's cached response instead of
    surfacing a 409 for an identical retry.
    """
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        cached = lookup_idempotency(
            db,
            org_id=org_id,
            actor_id=actor_id,
            method=method,
            path=path,
            key=key,
            payload_hash=payload_hash,
        )
        if cached is None:
            raise
        return cached
    return None


def enqueue_outbox(
    db: Session,
    *,
    org_id: str,
    site_id: str | None,
    event_type: str,
    entity_type: str,
    entity_id: str,
    payload: dict | None = None,
) -> OutboxEvent:
    """Persist a durable outbox event inside the caller's DB transaction."""
    event = OutboxEvent(
        org_id=org_id,
        site_id=site_id,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        payload_json=json.dumps(payload or {}, sort_keys=True, default=str),
        status="pending",
        attempts=0,
        available_at=datetime.now(UTC),
    )
    db.add(event)
    return event
