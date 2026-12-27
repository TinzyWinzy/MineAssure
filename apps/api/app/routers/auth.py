from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import (
    create_access_token,
    demo_login_email_allowed,
    dev_login_enabled,
    get_current_user,
    hash_password,
    memberships_of,
    password_needs_rehash,
    verify_password,
)
from app.config import settings
from app.db import get_db
from app.models import Membership, User
from app.oidc import (
    OidcError,
    authorization_url,
    build_state,
    discover,
    exchange_code,
    new_nonce,
    new_pkce_pair,
    parse_state,
    validate_id_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _session_token(user: User, db: Session) -> str:
    memberships = [
        {"org_id": m.org_id, "site_id": m.site_id, "role": m.role}
        for m in db.query(Membership).filter(Membership.user_id == user.id).all()
    ]
    return create_access_token(user.id, memberships)


class DevLoginRequest(BaseModel):
    email: str
    password: str


class DevLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


@router.post("/dev-login", response_model=DevLoginResponse)
def dev_login(body: DevLoginRequest, db: Session = Depends(get_db)):
    if not dev_login_enabled():
        raise HTTPException(status_code=403, detail="dev login disabled")
    if settings.environment not in (
        "development",
        "test",
    ) and not demo_login_email_allowed(body.email):
        raise HTTPException(
            status_code=403,
            detail="demo login is limited to demo.local accounts",
        )
    user = db.query(User).filter(User.email == body.email).first()
    if (
        user is None
        or not user.is_active
        or not verify_password(body.password, user.hashed_password)
    ):
        raise HTTPException(status_code=401, detail="invalid credentials")
    if password_needs_rehash(user.hashed_password):
        # Opportunistic upgrade, only after the password was verified.
        user.hashed_password = hash_password(body.password)
        db.commit()
    return DevLoginResponse(access_token=_session_token(user, db))


def _oidc_settings() -> tuple[str, str, str]:
    if not (
        settings.oidc_issuer and settings.oidc_client_id and settings.oidc_redirect_uri
    ):
        raise HTTPException(404, "OpenID Connect is not configured")
    return settings.oidc_issuer, settings.oidc_client_id, settings.oidc_redirect_uri


@router.get("/oidc/status")
def oidc_status():
    return {"enabled": bool(settings.oidc_issuer), "issuer": settings.oidc_issuer}


@router.get("/oidc/login")
def oidc_login():
    """Return the provider authorization URL, state and PKCE are generated here."""
    issuer, client_id, redirect_uri = _oidc_settings()
    try:
        config = discover(issuer)
    except OidcError as exc:
        raise HTTPException(503, str(exc)) from exc
    verifier, challenge = new_pkce_pair()
    nonce = new_nonce()
    state = build_state(settings.secret_key, nonce, verifier)
    return {
        "authorization_url": authorization_url(
            config,
            client_id=client_id,
            redirect_uri=redirect_uri,
            state=state,
            challenge=challenge,
            nonce=nonce,
        )
    }


@router.get("/oidc/callback", response_model=DevLoginResponse)
def oidc_callback(code: str, state: str, db: Session = Depends(get_db)):
    """Validate the provider response, then issue the ordinary session token."""
    issuer, client_id, redirect_uri = _oidc_settings()
    try:
        state_claims = parse_state(settings.secret_key, state)
        config = discover(issuer)
        tokens = exchange_code(
            config,
            code=code,
            verifier=state_claims["verifier"],
            client_id=client_id,
            client_secret=settings.oidc_client_secret,
            redirect_uri=redirect_uri,
        )
        identity = validate_id_token(
            tokens["id_token"],
            config,
            client_id=client_id,
            nonce=state_claims["nonce"],
        )
    except OidcError as exc:
        raise HTTPException(401, str(exc)) from exc
    email = identity.get("email")
    if not email or identity.get("email_verified") is not True:
        raise HTTPException(403, "identity provider returned no verified email")
    from sqlalchemy import func

    user = (
        db.query(User).filter(func.lower(User.email) == email.strip().lower()).first()
    )
    if user is None:
        raise HTTPException(403, "no MineAssure account for this identity")
    if not user.is_active:
        raise HTTPException(403, "account is inactive")
    if not db.query(Membership).filter(Membership.user_id == user.id).first():
        raise HTTPException(403, "account has no site access")
    return DevLoginResponse(access_token=_session_token(user, db))


@router.get("/me")
def me(user=Depends(get_current_user)):
    return {"id": user.id, "email": user.email, "memberships": memberships_of(user)}
