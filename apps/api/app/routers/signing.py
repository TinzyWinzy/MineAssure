"""Client-side public-key registration and signature verification."""

from __future__ import annotations

import base64
from typing import cast

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ec import EllipticCurvePublicKey
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.jws import public_jwk, thumbprint
from app.models import UserPublicKey, UserSigningKey

router = APIRouter(prefix="/signing", tags=["signing"])


class RegisterKeyIn(BaseModel):
    spki_b64: str


class VerifyIn(BaseModel):
    user_id: str
    payload: str
    signature_b64: str


@router.post("/keys")
def register_key(
    body: RegisterKeyIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    spki = base64.b64decode(body.spki_b64)
    # Validate it parses as a public key.
    from cryptography.hazmat.primitives import serialization

    try:
        serialization.load_der_public_key(spki)
    except (ValueError, TypeError):
        raise HTTPException(422, "invalid public key")
    record = UserPublicKey(user_id=user.id, spki_b64=body.spki_b64)
    db.add(record)
    db.commit()
    return {"id": record.id, "user_id": user.id}


@router.get("/keys/{user_id}/jwks")
def user_jwks(user_id: str, db: Session = Depends(get_db)):
    """Publish a user's active P-256 public keys as a JWK Set (RFC 7517).

    A verifier of a signed checkpoint needs the signer's public key and
    nothing else. Each key carries the RFC 7638 thumbprint as ``kid`` so
    the JWS header and this set can be matched without a shared
    registry.
    """
    keys: list[dict] = []
    seen: set[str] = set()

    def add(public_key) -> None:
        if (
            not isinstance(public_key, EllipticCurvePublicKey)
            or public_key.curve.name != "secp256r1"
        ):
            return
        jwk = public_jwk(public_key)
        jwk.update({"use": "sig", "alg": "ES256", "kid": thumbprint(jwk)})
        if jwk["kid"] not in seen:
            seen.add(jwk["kid"])
            keys.append(jwk)

    for record in db.query(UserPublicKey).filter_by(user_id=user_id, revoked_at=None):
        try:
            add(serialization.load_der_public_key(base64.b64decode(record.spki_b64)))
        except (ValueError, TypeError):
            continue
    for record in db.query(UserSigningKey).filter_by(user_id=user_id, revoked_at=None):
        try:
            add(serialization.load_pem_public_key(record.public_key_pem.encode()))
        except (ValueError, TypeError):
            continue
    if not keys:
        raise HTTPException(404, "no public keys registered")
    return {"keys": keys}


@router.post("/verify")
def verify(body: VerifyIn, db: Session = Depends(get_db)):
    record = (
        db.query(UserPublicKey)
        .filter_by(user_id=body.user_id, revoked_at=None)
        .order_by(UserPublicKey.created_at.desc())
        .first()
    )
    if record is None:
        raise HTTPException(404, "no public key registered")
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

    public_key = cast(
        EllipticCurvePublicKey,
        serialization.load_der_public_key(base64.b64decode(record.spki_b64)),
    )
    padded = body.signature_b64 + "=" * (-len(body.signature_b64) % 4)
    raw = base64.b64decode(padded)
    if len(raw) != 64:
        raise HTTPException(422, "invalid signature length")
    r = int.from_bytes(raw[:32], "big")
    s = int.from_bytes(raw[32:], "big")
    der_sig = encode_dss_signature(r, s)
    try:
        public_key.verify(
            der_sig, body.payload.encode("utf-8"), ec.ECDSA(hashes.SHA256())
        )
        return {"valid": True}
    except InvalidSignature:
        return {"valid": False}
