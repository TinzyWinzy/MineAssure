import logging

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

logger = logging.getLogger("mineassure.db")

engine = create_engine(settings.database_url, pool_pre_ping=True)
# expire_on_commit=False prevents post-commit lazy SELECT refresh queries
# (Root Cause A of P0-001 HTTP 500 responses after successful writes on
# pooled/serverless PostgreSQL connections).
SessionLocal = sessionmaker(
    bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
)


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
    """Reset tenant GUCs safely; invalidate the connection if reset fails."""
    try:
        db.execute(text("RESET app.current_org_id"))
        db.execute(text("RESET app.current_user_id"))
    except Exception:  # noqa: BLE001
        try:
            db.rollback()
            db.execute(text("RESET app.current_org_id"))
            db.execute(text("RESET app.current_user_id"))
        except Exception:  # noqa: BLE001
            # Never return a connection with potentially tainted session GUCs
            # to the pool.
            logger.warning("Invalidating database connection after failed GUC reset")
            try:
                db.invalidate()
            except Exception as exc:  # noqa: BLE001
                logger.warning("Database connection invalidation failed: %s", exc)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        clear_tenant_context(db)
        db.close()
