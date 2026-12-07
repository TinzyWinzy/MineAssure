from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def set_tenant_context(
    db, *, org_id: str | None = None, user_id: str | None = None
) -> None:
    """Set tenant/session GUCs for the current SQLAlchemy session.

    Session-level (not transaction-local) so the value survives mid-request
    ``db.commit()`` calls -- several reconcile/create flows commit and then
    continue querying. Cleared in :func:`get_db` finally so a pooled
    connection never leaks tenant context into the next request.
    """
    if user_id is not None:
        db.execute(
            text("SELECT set_config('app.current_user_id', :v, false)"),
            {"v": user_id},
        )
    if org_id is not None:
        db.execute(
            text("SELECT set_config('app.current_org_id', :v, false)"),
            {"v": org_id},
        )


def clear_tenant_context(db) -> None:
    try:
        db.execute(text("RESET app.current_org_id"))
        db.execute(text("RESET app.current_user_id"))
    except Exception:  # noqa: S110, BLE001
        # Best-effort cleanup in a finally path: the connection may already be
        # closed or broken, in which case there is nothing to leak.
        pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        clear_tenant_context(db)
        db.close()
