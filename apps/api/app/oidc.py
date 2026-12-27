"""OpenID Connect client core (RFC 6749, RFC 7636, RFC 8414, OIDC Core).

The pilot's only login was a development password path. This module adds
the standards path a customer actually deploys, authorization code with
PKCE against their identity provider, and validates the ID token before
any session is issued.

Design choices.

* Discovery, JWKS and the token endpoint are plain ``urllib`` calls, so no
  new runtime dependency is introduced.
* The ``state`` is a short lived encrypted token carrying the nonce and
  the PKCE verifier, encrypted with a key derived from the application
  secret. Nothing is stored server side, so the callback works on any
  instance, the verifier stays opaque to the browser, and tampering fails
  the authenticated decryption.
* The ID token is validated for signature, issuer, audience, expiry and
  nonce. MFA belongs to the identity provider, not to this application.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import urllib.parse
import urllib.request
from dataclasses import dataclass

from jwt import InvalidTokenError, get_unverified_header
from jwt import decode as jwt_decode

STATE_TTL_SECONDS = 600


class OidcError(Exception):
    """Identity configuration or token validation failed."""


@dataclass(frozen=True)
class OidcConfig:
    issuer: str
    authorization_endpoint: str
    token_endpoint: str
    jwks_uri: str
    userinfo_endpoint: str | None = None


_cache: dict[str, OidcConfig] = {}


def _fetch_json(url: str, timeout: int = 10) -> dict:
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def discover(issuer: str, *, refresh: bool = False) -> OidcConfig:
    """Read the provider metadata (RFC 8414 / OIDC Discovery)."""
    issuer = issuer.rstrip("/")
    if not refresh and issuer in _cache:
        return _cache[issuer]
    try:
        document = _fetch_json(f"{issuer}/.well-known/openid-configuration")
    except (OSError, ValueError) as exc:
        raise OidcError("identity provider discovery failed") from exc
    if document.get("issuer", "").rstrip("/") != issuer:
        raise OidcError("discovery issuer does not match the configured issuer")
    try:
        config = OidcConfig(
            issuer=issuer,
            authorization_endpoint=document["authorization_endpoint"],
            token_endpoint=document["token_endpoint"],
            jwks_uri=document["jwks_uri"],
            userinfo_endpoint=document.get("userinfo_endpoint"),
        )
    except KeyError as exc:
        raise OidcError(f"discovery document is missing {exc}") from exc
    _cache[issuer] = config
    return config


def jwks(config: OidcConfig) -> dict:
    try:
        return _fetch_json(config.jwks_uri)
    except (OSError, ValueError) as exc:
        raise OidcError("could not read the provider key set") from exc


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def code_challenge(verifier: str) -> str:
    """S256 challenge, RFC 7636 section 4.2."""
    return b64url(hashlib.sha256(verifier.encode("ascii")).digest())


def _state_cipher(secret: str):
    from cryptography.fernet import Fernet

    key = base64.urlsafe_b64encode(
        hashlib.sha256(f"mineassure:oidc-state:v1:{secret}".encode()).digest()
    )
    return Fernet(key)


def build_state(
    secret: str, nonce: str, verifier: str, return_to: str | None = None
) -> str:
    payload = json.dumps(
        {"nonce": nonce, "verifier": verifier, "return_to": return_to}
    ).encode("utf-8")
    return _state_cipher(secret).encrypt(payload).decode("ascii")


def parse_state(secret: str, state: str) -> dict:
    from cryptography.fernet import InvalidToken

    try:
        payload = json.loads(
            _state_cipher(secret).decrypt(state.encode("ascii"), ttl=STATE_TTL_SECONDS)
        )
    except (InvalidToken, ValueError, UnicodeError) as exc:
        raise OidcError("invalid or expired login state") from exc
    if not payload.get("nonce") or not payload.get("verifier"):
        raise OidcError("login state is incomplete")
    return payload


def authorization_url(
    config: OidcConfig,
    *,
    client_id: str,
    redirect_uri: str,
    state: str,
    challenge: str,
    nonce: str,
) -> str:
    query = urllib.parse.urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": "openid email profile",
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    return f"{config.authorization_endpoint}?{query}"


def exchange_code(
    config: OidcConfig,
    *,
    code: str,
    verifier: str,
    client_id: str,
    client_secret: str | None,
    redirect_uri: str,
    timeout: int = 15,
) -> dict:
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "client_id": client_id,
        "code_verifier": verifier,
    }
    if client_secret:
        form["client_secret"] = client_secret
    request = urllib.request.Request(
        config.token_endpoint,
        data=urllib.parse.urlencode(form).encode("ascii"),
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise OidcError("token exchange failed") from exc
    if "id_token" not in payload:
        raise OidcError("token response has no id_token")
    return payload


def validate_id_token(
    id_token: str,
    config: OidcConfig,
    *,
    client_id: str,
    nonce: str,
    keys: dict | None = None,
) -> dict:
    """Verify signature, issuer, audience, expiry and nonce."""
    key_set = keys if keys is not None else jwks(config)
    try:
        header = get_unverified_header(id_token)
    except InvalidTokenError as exc:
        raise OidcError("id_token is malformed") from exc
    kid = header.get("kid")
    candidates = [
        key for key in key_set.get("keys", []) if kid is None or key.get("kid") == kid
    ]
    if not candidates:
        raise OidcError("no matching provider key for the id_token")
    ALLOWED_ALGS = {
        "RSA": {"RS256", "RS384", "RS512", "PS256", "PS384", "PS512"},
        "EC": {"ES256", "ES384", "ES512"},
    }
    last_error: Exception | None = None
    for jwk in candidates:
        try:
            kty = jwk.get("kty")
            allowed = ALLOWED_ALGS.get(kty, set())
            alg = jwk.get("alg") or ("RS256" if kty == "RSA" else "ES256")
            if alg not in allowed:
                raise OidcError(f"unsupported or mismatched algorithm {alg} for {kty}")
            public_key = jwk_to_pem(jwk)
            claims = jwt_decode(
                id_token,
                public_key,
                algorithms=[alg],
                audience=client_id,
                issuer=config.issuer,
                options={"require": ["exp", "iat", "aud", "iss", "sub"]},
            )
        except (InvalidTokenError, ValueError) as exc:
            last_error = exc
            continue
        if claims.get("nonce") != nonce:
            raise OidcError("id_token nonce does not match the login state")
        return claims
    raise OidcError(f"id_token validation failed: {last_error}")


def b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def jwk_to_pem(jwk: dict) -> object:
    """Convert a JWK to a public key object for PyJWT."""
    from cryptography.hazmat.primitives.asymmetric import ec, rsa

    kind = jwk.get("kty")
    if kind == "RSA":
        return rsa.RSAPublicNumbers(
            int.from_bytes(b64url_decode(jwk["e"]), "big"),
            int.from_bytes(b64url_decode(jwk["n"]), "big"),
        ).public_key()
    if kind == "EC":
        return ec.EllipticCurvePublicNumbers(
            int.from_bytes(b64url_decode(jwk["x"]), "big"),
            int.from_bytes(b64url_decode(jwk["y"]), "big"),
            ec.SECP256R1(),
        ).public_key()
    raise OidcError(f"unsupported key type {kind}")


def new_pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    return verifier, code_challenge(verifier)


def new_nonce() -> str:
    return secrets.token_urlsafe(32)
