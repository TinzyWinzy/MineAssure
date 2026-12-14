"""OIDC login against a local fake provider. No network is used."""

import urllib.parse
from datetime import UTC, datetime, timedelta

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt import decode as jwt_decode
from jwt import encode as jwt_encode
from pydantic import ValidationError

from app.config import Settings, settings
from app.models import User
from app.oidc import (
    OidcConfig,
    OidcError,
    b64url,
    code_challenge,
    parse_state,
)

ISSUER = "https://idp.test"
CLIENT_ID = "mineassure-web"
REDIRECT = "http://127.0.0.1:8000/api/v1/auth/oidc/callback"


def _jwk(key: rsa.RSAPrivateKey) -> dict:
    numbers = key.public_key().public_numbers()

    def enc(value: int) -> str:
        return b64url(value.to_bytes((value.bit_length() + 7) // 8, "big"))

    return {
        "kty": "RSA",
        "kid": "test-key",
        "alg": "RS256",
        "n": enc(numbers.n),
        "e": enc(numbers.e),
    }


@pytest.fixture
def provider(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    config = OidcConfig(
        issuer=ISSUER,
        authorization_endpoint=f"{ISSUER}/authorize",
        token_endpoint=f"{ISSUER}/token",
        jwks_uri=f"{ISSUER}/jwks",
    )
    monkeypatch.setattr(settings, "oidc_issuer", ISSUER)
    monkeypatch.setattr(settings, "oidc_client_id", CLIENT_ID)
    monkeypatch.setattr(settings, "oidc_redirect_uri", REDIRECT)
    monkeypatch.setattr("app.routers.auth.discover", lambda issuer: config)
    monkeypatch.setattr("app.oidc.jwks", lambda config: {"keys": [_jwk(key)]})

    state = {}

    def exchange(config, **kwargs):
        state.update(kwargs)
        claims = {
            "iss": ISSUER,
            "aud": CLIENT_ID,
            "sub": "idp-subject-1",
            "email": "auditor@demo.local",
            "email_verified": True,
            "nonce": state["expected_nonce"],
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        }
        claims.update(state.get("overrides", {}))
        signing_key = state.get("signing_key", key)
        token = jwt_encode(
            claims, signing_key, algorithm="RS256", headers={"kid": "test-key"}
        )
        return {"id_token": token}

    monkeypatch.setattr("app.routers.auth.exchange_code", exchange)
    return {"key": key, "other": other, "state": state}


def _login(client) -> str:
    response = client.get("/api/v1/auth/oidc/login")
    assert response.status_code == 200, response.text
    url = response.json()["authorization_url"]
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    state = query["state"][0]
    verifier = parse_state(settings.secret_key, state)["verifier"]
    assert query["code_challenge"][0] == code_challenge(verifier)
    assert query["code_challenge_method"][0] == "S256"
    return state


def test_login_and_callback_issue_a_session(client, db, pilot, provider):
    state = _login(client)
    provider["state"]["expected_nonce"] = parse_state(settings.secret_key, state)[
        "nonce"
    ]
    provider["state"]["overrides"] = {
        "email": db.get(User, pilot["users"]["auditor"]).email
    }
    response = client.get(
        "/api/v1/auth/oidc/callback", params={"code": "one-time-code", "state": state}
    )
    assert response.status_code == 200, response.text
    claims = jwt_decode(
        response.json()["access_token"], settings.secret_key, algorithms=["HS256"]
    )
    assert claims["sub"] == pilot["users"]["auditor"]
    assert provider["state"]["code"] == "one-time-code"


def test_tampered_state_is_rejected(client, provider):
    state = _login(client)
    tampered = state[:-4] + ("AAAA" if not state.endswith("AAAA") else "BBBB")
    response = client.get(
        "/api/v1/auth/oidc/callback",
        params={"code": "c", "state": tampered},
    )
    assert response.status_code == 401


@pytest.mark.parametrize(
    "overrides",
    [
        {"nonce": "wrong-nonce"},
        {"aud": "another-client"},
        {"exp": datetime(2020, 1, 1, tzinfo=UTC)},
        {"iss": "https://evil.test"},
    ],
    ids=["nonce", "audience", "expired", "issuer"],
)
def test_bad_id_token_claims_are_rejected(client, provider, overrides, pilot):
    state = _login(client)
    provider["state"]["expected_nonce"] = parse_state(settings.secret_key, state)[
        "nonce"
    ]
    provider["state"]["overrides"] = overrides
    response = client.get(
        "/api/v1/auth/oidc/callback", params={"code": "c", "state": state}
    )
    assert response.status_code == 401, response.text


def test_wrong_signing_key_is_rejected(client, provider):
    state = _login(client)
    provider["state"]["expected_nonce"] = parse_state(settings.secret_key, state)[
        "nonce"
    ]
    provider["state"]["signing_key"] = provider["other"]
    response = client.get(
        "/api/v1/auth/oidc/callback", params={"code": "c", "state": state}
    )
    assert response.status_code == 401


def test_unknown_or_inactive_account_is_rejected(client, db, pilot, provider):
    state = _login(client)
    provider["state"]["expected_nonce"] = parse_state(settings.secret_key, state)[
        "nonce"
    ]
    provider["state"]["overrides"] = {"email": "nobody@demo.local"}
    response = client.get(
        "/api/v1/auth/oidc/callback", params={"code": "c", "state": state}
    )
    assert response.status_code == 403

    user = db.get(User, pilot["users"]["auditor"])
    user.is_active = False
    db.flush()
    state = _login(client)
    provider["state"]["expected_nonce"] = parse_state(settings.secret_key, state)[
        "nonce"
    ]
    provider["state"]["overrides"] = {}
    response = client.get(
        "/api/v1/auth/oidc/callback", params={"code": "c", "state": state}
    )
    assert response.status_code == 403


def test_status_reflects_configuration(client, monkeypatch):
    monkeypatch.setattr(settings, "oidc_issuer", None)
    assert client.get("/api/v1/auth/oidc/status").json()["enabled"] is False
    monkeypatch.setattr(settings, "oidc_issuer", ISSUER)
    assert client.get("/api/v1/auth/oidc/status").json() == {
        "enabled": True,
        "issuer": ISSUER,
    }


def test_configuration_requires_client_and_redirect():
    with pytest.raises(ValidationError):
        Settings(oidc_issuer=ISSUER)


def test_state_is_opaque_and_expires():
    from app.oidc import build_state

    verifier, nonce = "verifier-1234567890abcdef", "nonce-1234567890abcdef"
    state = build_state(settings.secret_key, nonce, verifier)
    assert verifier not in state and nonce not in state
    payload = parse_state(settings.secret_key, state)
    assert payload["verifier"] == verifier and payload["nonce"] == nonce
    with pytest.raises(OidcError):
        parse_state("another-secret", state)
