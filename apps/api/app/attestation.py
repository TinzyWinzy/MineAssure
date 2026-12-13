"""Approval/export attestation hashing.

New attestations hash the RFC 8785 (JCS) canonical form, so an external
verifier can reproduce the hash with any standard JCS implementation
instead of re-implementing Python's ``json.dumps`` quirks. Records
written before this change used the legacy encoder, which sorted by code
point and coerced unknown types with ``default=str``. Both encoders are
kept: ``classify_attestation`` says which one produced a stored hash, so
old attestations stay verifiable and are not silently relabelled.

This is tamper-evidence, not legal non-repudiation. It proves the payload
was not changed after hashing. It does not prove who approved it without
a signature over the hash.
"""

from __future__ import annotations

import hashlib
import json

from app.jcs import dumps as jcs_dumps


def legacy_canonical_payload(parts: dict) -> str:
    """The pre-RFC-8785 encoder. Verify-only; do not use for new records."""
    return json.dumps(parts, sort_keys=True, separators=(",", ":"), default=str)


def canonical_payload(parts: dict) -> str:
    """RFC 8785 canonical JSON text."""
    return jcs_dumps(parts)


def attestation_hash(parts: dict) -> str:
    return hashlib.sha256(canonical_payload(parts).encode("utf-8")).hexdigest()


def legacy_attestation_hash(parts: dict) -> str:
    return hashlib.sha256(legacy_canonical_payload(parts).encode("utf-8")).hexdigest()


def classify_attestation(parts: dict, expected_hash: str) -> str | None:
    """Return ``jcs`` or ``legacy`` for a stored hash, or None on mismatch.

    Try the current encoding first. The legacy encoder is only consulted
    when it differs, which keeps verification honest for records written
    before the upgrade without accepting a wrong hash.
    """
    if attestation_hash(parts) == expected_hash:
        return "jcs"
    if legacy_attestation_hash(parts) == expected_hash:
        return "legacy"
    return None
