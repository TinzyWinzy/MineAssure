"""JOSE ES256 round trips, JWK shape and RFC 7638 thumbprints."""

import base64
import hashlib

import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app.jws import (
    JWSError,
    b64url,
    public_jwk,
    sign_jws,
    thumbprint,
    verify_jws,
)


@pytest.fixture
def key():
    return ec.generate_private_key(ec.SECP256R1())


def test_sign_verify_roundtrip(key):
    payload = b'{"origin":"mineassure/audit/acme/site-1","tree_size":3}'
    token = sign_jws(payload, key)
    assert token.count(".") == 2
    assert verify_jws(token, key.public_key()) == payload


def test_tampered_payload_fails(key):
    token = sign_jws(b"original", key)
    header, _, signature = token.split(".")
    forged = f"{header}.{b64url(b'tampered')}.{signature}"
    with pytest.raises(JWSError):
        verify_jws(forged, key.public_key())


def test_wrong_key_fails(key):
    token = sign_jws(b"payload", key)
    other = ec.generate_private_key(ec.SECP256R1())
    with pytest.raises(JWSError):
        verify_jws(token, other.public_key())


def test_malformed_token_fails(key):
    with pytest.raises(JWSError):
        verify_jws("not-a-jws", key.public_key())


def test_public_jwk_shape_and_thumbprint(key):
    jwk = public_jwk(key.public_key())
    assert set(jwk) == {"kty", "crv", "x", "y"}
    assert jwk["kty"] == "EC" and jwk["crv"] == "P-256"
    assert len(base64.urlsafe_b64decode(jwk["x"] + "==")) == 32

    kid = thumbprint(jwk)
    # RFC 7638: hash the required members in lexicographic order, no spaces.
    expected_text = '{{"crv":"P-256","kty":"EC","x":"{}","y":"{}"}}'.format(
        jwk["x"], jwk["y"]
    )
    expected = (
        base64.urlsafe_b64encode(hashlib.sha256(expected_text.encode()).digest())
        .decode()
        .rstrip("=")
    )
    assert kid == expected
    # Member insertion order must not matter.
    assert thumbprint(dict(reversed(list(jwk.items())))) == kid
