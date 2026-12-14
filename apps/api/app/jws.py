"""JOSE helpers for ES256 signatures and JWK thumbprints.

RFC 7515 (JWS), RFC 7518 (ES256 over P-256), RFC 7517 (JWK) and RFC 7638
(thumbprint). The existing signature columns store a bare DER signature,
which only this codebase can verify. A JWS compact token carries the
algorithm in its header, and a JWK thumbprint gives every key a stable
``kid`` derived from the key itself, so an external auditor can verify a
signed checkpoint with any off-the-shelf JOSE library and no shared code.
"""

from __future__ import annotations

import base64
import hashlib
import json

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ec import (
    EllipticCurvePrivateKey,
    EllipticCurvePublicKey,
)
from cryptography.hazmat.primitives.asymmetric.utils import (
    decode_dss_signature,
    encode_dss_signature,
)


class JWSError(ValueError):
    pass


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def public_jwk(public_key: EllipticCurvePublicKey) -> dict:
    """RFC 7518 section 6.2.1.2 minimal EC public JWK."""
    numbers = public_key.public_numbers()
    size = (public_key.curve.key_size + 7) // 8
    return {
        "kty": "EC",
        "crv": "P-256",
        "x": b64url(numbers.x.to_bytes(size, "big")),
        "y": b64url(numbers.y.to_bytes(size, "big")),
    }


def thumbprint(jwk: dict) -> str:
    """RFC 7638 thumbprint over the required members in lexicographic order."""
    required = {
        "EC": ("crv", "kty", "x", "y"),
    }.get(jwk.get("kty"))
    if not required:
        raise JWSError("unsupported key type for a thumbprint")
    canonical = "{" + ",".join(f'"{name}":"{jwk[name]}"' for name in required) + "}"
    return b64url(hashlib.sha256(canonical.encode("utf-8")).digest())


def _raw_signature_to_der(raw: bytes) -> bytes:
    if len(raw) != 64:
        raise JWSError("ES256 signatures are 64 bytes")
    return encode_dss_signature(
        int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")
    )


def _der_signature_to_raw(der: bytes) -> bytes:
    r, s = decode_dss_signature(der)
    return r.to_bytes(32, "big") + s.to_bytes(32, "big")


def sign_jws(
    payload: bytes,
    private_key: EllipticCurvePrivateKey,
    kid: str | None = None,
) -> str:
    """Compact JWS with an ES256 signature and an optional key id."""
    header_fields = {"alg": "ES256"}
    if kid:
        header_fields["kid"] = kid
    header = b64url(json.dumps(header_fields, separators=(",", ":")).encode())
    signing_input = f"{header}.{b64url(payload)}"
    der = private_key.sign(signing_input.encode("ascii"), ec.ECDSA(hashes.SHA256()))
    return f"{signing_input}.{b64url(_der_signature_to_raw(der))}"


def verify_jws(token: str, public_key: EllipticCurvePublicKey) -> bytes:
    """Verify a compact ES256 JWS and return the payload bytes."""
    try:
        header_b64, payload_b64, signature_b64 = token.split(".")
    except ValueError as exc:
        raise JWSError("malformed compact JWS") from exc
    header = json.loads(b64url_decode(header_b64))
    if header.get("alg") != "ES256":
        raise JWSError("unsupported JWS algorithm")
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    der = _raw_signature_to_der(b64url_decode(signature_b64))
    try:
        public_key.verify(der, signing_input, ec.ECDSA(hashes.SHA256()))
    except InvalidSignature as exc:
        raise JWSError("invalid JWS signature") from exc
    return b64url_decode(payload_b64)
