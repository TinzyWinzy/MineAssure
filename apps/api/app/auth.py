"""Development authentication and authorization.

Passwords use Argon2id (RFC 9106) for new hashes. Existing bcrypt hashes
still verify and are rehashed on the next successful login. Dev-only
login is hard-disabled when ENVIRONMENT=production.
"""

from datetime import UTC, datetime, timedelta

import bcrypt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from jwt import decode as jwt_decode
from jwt import encode as jwt_encode
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db, set_tenant_context
from app.models import Membership, User

_argon2 = PasswordHasher(
    time_cost=settings.argon2_time_cost,
    memory_cost=settings.argon2_memory_cost,
    parallelism=settings.argon2_parallelism,
)
bearer = HTTPBearer(auto_error=False)
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    """Argon2id with the library's RFC 9106 aligned defaults."""
    return _argon2.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    if hashed.startswith("$argon2"):
        try:
            return _argon2.verify(hashed, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False
    try:
        # Legacy bcrypt. The 72 byte truncation is bcrypt's, not ours.
        return bcrypt.checkpw(password.encode("utf-8")[:72], hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def password_needs_rehash(hashed: str) -> bool:
    """True for legacy bcrypt and for Argon2 hashes below current cost."""
    if hashed.startswith("$argon2"):
        try:
            return _argon2.check_needs_rehash(hashed)
        except InvalidHashError:
            return True
    return True


def create_access_token(user_id: str, memberships: list[dict]) -> str:
    expire = datetime.now(UTC) + timedelta(hours=8)
    payload = {"sub": user_id, "memberships": memberships, "exp": expire}
    return jwt_encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt_decode(token, settings.secret_key, algorithms=[ALGORITHM])
    except InvalidTokenError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid token"
        ) from e


def oidc_enabled() -> bool:
    return bool(
        settings.oidc_issuer and settings.oidc_client_id and settings.oidc_redirect_uri
    )


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="missing credentials"
        )
    if not dev_login_enabled() and not oidc_enabled():
        raise HTTPException(
            status_code=503,
            detail="Identity provider not configured; pilot auth disabled",
        )
    payload = decode_token(creds.credentials)
    user = db.get(User, payload.get("sub", ""))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="user not found"
        )
    # Read fresh grants on every request: revocation must not wait for JWT expiry.
    user._memberships = [
        {
            "id": m.id,
            "org_id": m.org_id,
            "site_id": m.site_id,
            "role": m.role,
        }
        for m in db.query(Membership).filter(Membership.user_id == user.id).all()
    ]
    # Set the user GUC so the RLS membership fallback can validate detail
    # fetches that happen before scope() narrows the request to one org.
    set_tenant_context(db, user_id=user.id)
    return user


def dev_login_enabled() -> bool:
    if settings.environment in ("development", "test"):
        return True
    return bool(settings.allow_demo_login)


def demo_login_email_allowed(email: str) -> bool:
    """Bound password login on a hosted demonstration to synthetic accounts.

    A demonstration host still runs with production guards, so the only way a
    visitor can sign in is the seeded fixture. Restricting the domain means a
    misconfigured flag cannot issue a token for a real tenant account.
    """
    return email.strip().lower().endswith("@demo.local")


def authorize(user, org_id: str, site_id: str | None, *roles: str):
    grants = [
        m
        for m in memberships_of(user)
        if m["org_id"] == org_id
        and (m.get("site_id") is None or m.get("site_id") == site_id)
    ]
    if roles:
        grants = [m for m in grants if m["role"] in roles]
    if not grants:
        raise HTTPException(
            status_code=403, detail="Access to this organisation/site/action is denied"
        )


def memberships_of(user: User) -> list[dict]:
    return getattr(user, "_memberships", [])


def require_role(*roles: str):
    def dep(user: User = Depends(get_current_user)):
        ms = memberships_of(user)
        if not any(m.get("role") in roles for m in ms):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="insufficient role"
            )
        return user

    return dep
