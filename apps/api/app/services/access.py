"""Scoped authorization and append-only application audit helpers."""

import json
import uuid
from contextvars import ContextVar

from fastapi import HTTPException

from app.auth import authorize, memberships_of
from app.db import set_tenant_context
from app.models import AuditEvent, Site

READ_ROLES = (
    "tenant_admin",
    "contract_preparer",
    "contract_approver",
    "operations_verifier",
    "ap_analyst",
    "finance_approver",
    "auditor",
)
request_id_context: ContextVar[str | None] = ContextVar("request_id", default=None)


def scope(db, user, org_id, site_id, *roles):
    authorize(user, org_id, site_id, *(roles or READ_ROLES))
    # Set tenant context *before* any tenant table is read in this request so
    # row-level security (when the app connects as mineassure_app) filters to
    # this organisation. Detail routes that fetch by id before scope() runs
    # are covered by the membership fallback in the RLS policy, which uses
    # app.current_user_id (set in app.auth.get_current_user).
    set_tenant_context(db, user_id=user.id, org_id=org_id)
    site = db.get(Site, site_id) if site_id else None
    if site_id and (not site or site.org_id != org_id):
        raise HTTPException(404, "Site not found")


def entity_scope(db, user, entity, *roles):
    if entity is None:
        raise HTTPException(404, "Record not found")
    scope(db, user, entity.org_id, entity.site_id, *roles)
    return entity


def effective_roles(user, org_id: str, site_id: str | None) -> list[str]:
    """Roles the user currently holds for one organisation and site.

    Used to record the authorization context at decision time. A
    membership with a null site applies to every site in the organisation,
    which is the same rule ``authorize`` applies.
    """
    return sorted(
        {
            membership["role"]
            for membership in memberships_of(user)
            if membership["org_id"] == org_id
            and (
                membership.get("site_id") is None
                or membership.get("site_id") == site_id
            )
        }
    )


def authorization_grants(
    user, org_id: str, site_id: str | None, role: str
) -> list[dict]:
    """Grants that satisfy one role requirement in a total order.

    ``authorize`` accepts any matching grant, so the audit record keeps all
    of them. The order is site scope before organisation scope, then grant
    id ascending. Without a total order the same logical decision could
    serialize two different arrays and produce two different bundle hashes.
    """
    grants = [
        {
            "grant_id": membership["id"],
            "role": membership["role"],
            "site_id": membership.get("site_id"),
        }
        for membership in memberships_of(user)
        if membership["org_id"] == org_id
        and membership["role"] == role
        and (membership.get("site_id") is None or membership.get("site_id") == site_id)
    ]
    return sorted(
        grants,
        key=lambda grant: (grant["site_id"] is None, grant["grant_id"]),
    )


def audit(db, user, entity, action, details=None, entity_type=None):
    db.add(
        AuditEvent(
            org_id=entity.org_id,
            site_id=getattr(entity, "site_id", None),
            actor_id=user.id,
            action=action,
            entity_type=entity_type or entity.__tablename__,
            entity_id=entity.id,
            new_value=json.dumps(details or {}, default=str, sort_keys=True),
            request_id=request_id_context.get() or str(uuid.uuid4()),
        )
    )


def fields(row, *names):
    result = {}
    for name in names:
        value = getattr(row, name)
        result[name] = (
            value.isoformat()
            if hasattr(value, "isoformat")
            else str(value)
            if hasattr(value, "as_tuple")
            else value
        )
    return result
