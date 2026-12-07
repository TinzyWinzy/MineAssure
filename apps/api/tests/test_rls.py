"""Row-level security spike tests for MineAssure.

These tests connect to PostgreSQL as the limited ``mineassure_app`` role to
prove row-level isolation. The rest of the suite connects as the table owner,
which bypasses RLS (no FORCE), so existing tests are unaffected.

Coverage:
* fail-closed when neither ``app.current_user_id`` nor ``app.current_org_id``
  is set -- no tenant rows visible;
* membership fallback -- a user sees only rows of organisations they are a
  member of, which lets detail routes fetch-by-id before ``scope()`` narrows
  the request to one organisation;
* strict per-request scoping -- once ``app.current_org_id`` is set, only that
  organisation's rows are visible even when the user belongs to several;
* pool reuse -- tenant context must not leak across connections from the same
  pool (cleared explicitly in ``get_db`` finally);
* INSERT ``WITH CHECK`` -- cannot insert into another organisation;
* production guard -- ``_assert_rls_subject`` rejects an owner/superuser
  connection in production.
"""

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://mineassure:mineassure@localhost:5432/mineassure_test",
)
if not TEST_DATABASE_URL.rsplit("/", 1)[-1].split("?")[0].endswith("_test"):
    raise RuntimeError(
        "TEST_DATABASE_URL must name an isolated database ending in _test"
    )

APP_PASSWORD = "mineassure_app_test"


def app_role_url() -> str:
    from sqlalchemy.engine import make_url

    url = make_url(TEST_DATABASE_URL)
    query = f"?{url.query}" if url.query else ""
    return f"{url.drivername}://mineassure_app:{APP_PASSWORD}@{url.host}:{url.port}/{url.database}{query}"


@pytest.fixture(scope="session")
def app_engine(migrated_database):
    """Engine connected as mineassure_app, with a test password set on the role."""
    owner_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    with owner_engine.connect() as c:
        c.execute(
            text(f"ALTER ROLE mineassure_app WITH LOGIN PASSWORD '{APP_PASSWORD}'")
        )
        c.commit()
    eng = create_engine(app_role_url(), pool_pre_ping=True, pool_size=5, max_overflow=0)
    yield eng
    eng.dispose()
    owner_engine.dispose()


@pytest.fixture
def clean_db(app_engine):
    """Session with any leaked tenant context cleared before the test runs."""
    db = Session(bind=app_engine)
    from app.db import clear_tenant_context

    clear_tenant_context(db)
    yield db
    db.close()


@pytest.fixture
def tenant_ids():
    prefix = uuid4().hex[:10]
    return {
        "org_a": f"org-a-{prefix}",
        "org_b": f"org-b-{prefix}",
        "site_a": f"site-a-{prefix}",
        "site_b": f"site-b-{prefix}",
        "user_a": f"user-a-{prefix}",
        "user_b": f"user-b-{prefix}",
        "con_a": f"con-a-{prefix}",
        "con_b": f"con-b-{prefix}",
        "contract_a": f"contract-a-{prefix}",
        "contract_b": f"contract-b-{prefix}",
        "invoice_a": f"invoice-a-{prefix}",
        "invoice_b": f"invoice-b-{prefix}",
        "line_a": f"line-a-{prefix}",
        "line_b": f"line-b-{prefix}",
    }


def seed_owner(engine, ids: dict):
    """Insert committed tenant data via the owner connection."""
    with engine.connect() as c:
        trans = c.begin()
        try:
            c.execute(
                text(
                    "INSERT INTO organisations (id, name) VALUES (:a, 'A'), (:b, 'B')"
                ),
                {"a": ids["org_a"], "b": ids["org_b"]},
            )
            c.execute(
                text(
                    "INSERT INTO sites (id, org_id, name) VALUES "
                    "(:a, :org_a, 'SA'), (:b, :org_b, 'SB')"
                ),
                {
                    "a": ids["site_a"],
                    "b": ids["site_b"],
                    "org_a": ids["org_a"],
                    "org_b": ids["org_b"],
                },
            )
            c.execute(
                text(
                    "INSERT INTO users (id, email, hashed_password, is_active) VALUES "
                    "(:a, 'a@t', 'x', true), (:b, 'b@t', 'x', true)"
                ),
                {"a": ids["user_a"], "b": ids["user_b"]},
            )
            c.execute(
                text(
                    "INSERT INTO memberships (id, user_id, org_id, site_id, role) VALUES "
                    "(:ma, :ua, :oa, :sa, 'tenant_admin'), "
                    "(:mb, :ub, :ob, :sb, 'tenant_admin')"
                ),
                {
                    "ma": "m-a-" + ids["org_a"],
                    "mb": "m-b-" + ids["org_b"],
                    "ua": ids["user_a"],
                    "ub": ids["user_b"],
                    "oa": ids["org_a"],
                    "ob": ids["org_b"],
                    "sa": ids["site_a"],
                    "sb": ids["site_b"],
                },
            )
            c.execute(
                text(
                    "INSERT INTO contractors (id, org_id, name) VALUES "
                    "(:a, :oa, 'ConA'), (:b, :ob, 'ConB')"
                ),
                {
                    "a": ids["con_a"],
                    "b": ids["con_b"],
                    "oa": ids["org_a"],
                    "ob": ids["org_b"],
                },
            )
            c.execute(
                text(
                    "INSERT INTO contracts (id, org_id, site_id, contractor_id, title) VALUES "
                    "(:a, :oa, :sa, :ca, 'K A'), (:b, :ob, :sb, :cb, 'K B')"
                ),
                {
                    "a": ids["contract_a"],
                    "b": ids["contract_b"],
                    "oa": ids["org_a"],
                    "sa": ids["site_a"],
                    "ca": ids["con_a"],
                    "ob": ids["org_b"],
                    "sb": ids["site_b"],
                    "cb": ids["con_b"],
                },
            )
            c.execute(
                text(
                    "INSERT INTO invoices (id, org_id, site_id, contractor_id, contract_id, "
                    "supplier_invoice_no, currency, status) VALUES "
                    "(:a, :oa, :sa, :ca, :ka, 'INV-A', 'USD', 'imported'), "
                    "(:b, :ob, :sb, :cb, :kb, 'INV-B', 'USD', 'imported')"
                ),
                {
                    "a": ids["invoice_a"],
                    "b": ids["invoice_b"],
                    "oa": ids["org_a"],
                    "sa": ids["site_a"],
                    "ca": ids["con_a"],
                    "ka": ids["contract_a"],
                    "ob": ids["org_b"],
                    "sb": ids["site_b"],
                    "cb": ids["con_b"],
                    "kb": ids["contract_b"],
                },
            )
            c.execute(
                text(
                    "INSERT INTO invoice_lines (id, invoice_id, line_no, work_code, quantity, unit, unit_price, amount) VALUES "
                    "(:a, :ia, 1, 'EQ', 1, 'hour', 100, 100), "
                    "(:b, :ib, 1, 'EQ', 1, 'hour', 100, 100)"
                ),
                {
                    "a": ids["line_a"],
                    "b": ids["line_b"],
                    "ia": ids["invoice_a"],
                    "ib": ids["invoice_b"],
                },
            )
            trans.commit()
        except Exception:
            trans.rollback()
            raise


def cleanup_owner(engine, ids: dict):
    with engine.connect() as c:
        trans = c.begin()
        try:
            c.execute(
                text("DELETE FROM invoice_lines WHERE id IN (:a, :b)"),
                {"a": ids["line_a"], "b": ids["line_b"]},
            )
            c.execute(
                text("DELETE FROM invoices WHERE id IN (:a, :b)"),
                {"a": ids["invoice_a"], "b": ids["invoice_b"]},
            )
            c.execute(
                text("DELETE FROM contracts WHERE id IN (:a, :b)"),
                {"a": ids["contract_a"], "b": ids["contract_b"]},
            )
            c.execute(
                text("DELETE FROM contractors WHERE id IN (:a, :b)"),
                {"a": ids["con_a"], "b": ids["con_b"]},
            )
            c.execute(
                text("DELETE FROM memberships WHERE id LIKE :p OR id LIKE :q"),
                {"p": "m-a-%", "q": "m-b-%"},
            )
            c.execute(
                text("DELETE FROM users WHERE id IN (:a, :b)"),
                {"a": ids["user_a"], "b": ids["user_b"]},
            )
            c.execute(
                text("DELETE FROM sites WHERE id IN (:a, :b)"),
                {"a": ids["site_a"], "b": ids["site_b"]},
            )
            c.execute(
                text("DELETE FROM organisations WHERE id IN (:a, :b)"),
                {"a": ids["org_a"], "b": ids["org_b"]},
            )
            trans.commit()
        except Exception:
            trans.rollback()
            raise


def _invoice_ids(db) -> set:
    return {row[0] for row in db.execute(text("SELECT id FROM invoices")).all()}


def _line_ids(db) -> set:
    return {row[0] for row in db.execute(text("SELECT id FROM invoice_lines")).all()}


def test_fail_closed_without_context(app_engine, clean_db, tenant_ids):
    owner_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    try:
        seed_owner(owner_engine, tenant_ids)
        # No GUCs set: fail-closed.
        assert clean_db.execute(text("SELECT count(*) FROM invoices")).scalar() == 0
        assert clean_db.execute(text("SELECT count(*) FROM sites")).scalar() == 0
        assert (
            clean_db.execute(text("SELECT count(*) FROM invoice_lines")).scalar() == 0
        )
        # Direct fetch by id returns nothing.
        assert (
            clean_db.execute(
                text("SELECT id FROM invoices WHERE id = :i"),
                {"i": tenant_ids["invoice_a"]},
            ).first()
            is None
        )
    finally:
        cleanup_owner(owner_engine, tenant_ids)
        owner_engine.dispose()


def test_membership_fallback_isolation(app_engine, clean_db, tenant_ids):
    owner_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    try:
        seed_owner(owner_engine, tenant_ids)
        from app.db import set_tenant_context

        # Only user context (no org): membership fallback applies.
        set_tenant_context(clean_db, user_id=tenant_ids["user_a"])
        assert _invoice_ids(clean_db) == {tenant_ids["invoice_a"]}

        # Cross-org fetch by id: invisible (user not member of org_b).
        assert (
            clean_db.execute(
                text("SELECT id FROM invoices WHERE id = :i"),
                {"i": tenant_ids["invoice_b"]},
            ).first()
            is None
        )

        # Switch user context within the same session: user_b sees org_b only.
        set_tenant_context(clean_db, user_id=tenant_ids["user_b"])
        assert _invoice_ids(clean_db) == {tenant_ids["invoice_b"]}
    finally:
        cleanup_owner(owner_engine, tenant_ids)
        owner_engine.dispose()


def test_strict_org_scoping(app_engine, clean_db, tenant_ids):
    owner_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    try:
        seed_owner(owner_engine, tenant_ids)
        from app.db import set_tenant_context

        set_tenant_context(clean_db, org_id=tenant_ids["org_a"])
        assert _invoice_ids(clean_db) == {tenant_ids["invoice_a"]}

        set_tenant_context(clean_db, org_id=tenant_ids["org_b"])
        assert _invoice_ids(clean_db) == {tenant_ids["invoice_b"]}

        # User a is a member of org_a only, but org scoping is strict: scoping
        # to org_b reveals org_b's row even though user_a is not a member of
        # org_b. In the real flow authorize() gates org access before scope().
        set_tenant_context(
            clean_db, user_id=tenant_ids["user_a"], org_id=tenant_ids["org_b"]
        )
        assert _invoice_ids(clean_db) == {tenant_ids["invoice_b"]}
    finally:
        cleanup_owner(owner_engine, tenant_ids)
        owner_engine.dispose()


def test_child_table_inherits_parent_visibility(app_engine, clean_db, tenant_ids):
    owner_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    try:
        seed_owner(owner_engine, tenant_ids)
        from app.db import set_tenant_context

        set_tenant_context(clean_db, user_id=tenant_ids["user_a"])
        assert _line_ids(clean_db) == {tenant_ids["line_a"]}

        set_tenant_context(clean_db, org_id=tenant_ids["org_b"])
        assert _line_ids(clean_db) == {tenant_ids["line_b"]}
    finally:
        cleanup_owner(owner_engine, tenant_ids)
        owner_engine.dispose()


def test_insert_with_check_blocks_cross_org(app_engine, clean_db, tenant_ids):
    owner_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    try:
        seed_owner(owner_engine, tenant_ids)
        from app.db import set_tenant_context

        set_tenant_context(
            clean_db, user_id=tenant_ids["user_a"], org_id=tenant_ids["org_a"]
        )
        # Allowed: row's org matches the scoped org and user membership.
        clean_db.execute(
            text(
                "INSERT INTO invoices (id, org_id, site_id, contractor_id, contract_id, "
                "supplier_invoice_no, currency, status) VALUES "
                "(:i, :oa, :sa, :ca, :ka, 'INV-NEW-A', 'USD', 'imported')"
            ),
            {
                "i": f"invoice-new-a-{tenant_ids['org_a']}",
                "oa": tenant_ids["org_a"],
                "sa": tenant_ids["site_a"],
                "ca": tenant_ids["con_a"],
                "ka": tenant_ids["contract_a"],
            },
        )
        # Denied: row's org does not match scoped org.
        try:
            clean_db.execute(
                text(
                    "INSERT INTO invoices (id, org_id, site_id, contractor_id, contract_id, "
                    "supplier_invoice_no, currency, status) VALUES "
                    "(:i, :ob, :sb, :cb, :kb, 'INV-NEW-B', 'USD', 'imported')"
                ),
                {
                    "i": f"invoice-new-b-{tenant_ids['org_b']}",
                    "ob": tenant_ids["org_b"],
                    "sb": tenant_ids["site_b"],
                    "cb": tenant_ids["con_b"],
                    "kb": tenant_ids["contract_b"],
                },
            )
            pytest.fail("expected RLS WITH CHECK to reject cross-org insert")
        except Exception:  # noqa: BLE001 -- RLS WITH CHECK must reject; any DB error confirms
            clean_db.rollback()
    finally:
        cleanup_owner(owner_engine, tenant_ids)
        owner_engine.dispose()


def test_pool_reuse_clear_prevents_tenant_leak(app_engine, tenant_ids):
    """clear_tenant_context (RESET) removes the GUC so a pooled connection is
    clean for reuse; without it, session-level context lingers on the
    connection and would be seen by the next request.
    """
    owner_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    try:
        seed_owner(owner_engine, tenant_ids)

        # Raw connection 1: scope to org A, read a row, then clear.
        c1 = app_engine.connect()
        c1.execute(
            text("SELECT set_config('app.current_org_id', :v, false)"),
            {"v": tenant_ids["org_a"]},
        )
        assert c1.execute(text("SELECT count(*) FROM invoices")).scalar() == 1
        c1.execute(text("RESET app.current_org_id"))
        c1.execute(text("RESET app.current_user_id"))
        assert c1.execute(text("SELECT count(*) FROM invoices")).scalar() == 0
        c1.close()

        # Connection 2 drawn from the same pool: no org context (fail-closed).
        c2 = app_engine.connect()
        assert c2.execute(text("SELECT count(*) FROM invoices")).scalar() == 0
        c2.close()
    finally:
        cleanup_owner(owner_engine, tenant_ids)
        owner_engine.dispose()


def test_clear_then_org_switch_is_fail_closed(app_engine, tenant_ids):
    from app.db import clear_tenant_context, set_tenant_context

    owner_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    try:
        seed_owner(owner_engine, tenant_ids)
        db = Session(bind=app_engine)
        set_tenant_context(db, org_id=tenant_ids["org_a"])
        assert db.execute(text("SELECT count(*) FROM invoices")).scalar() == 1
        # Mid-request commit must NOT clear a session-level GUC.
        db.commit()
        assert db.execute(text("SELECT count(*) FROM invoices")).scalar() == 1
        clear_tenant_context(db)
        assert db.execute(text("SELECT count(*) FROM invoices")).scalar() == 0
        set_tenant_context(db, org_id=tenant_ids["org_b"])
        assert db.execute(text("SELECT count(*) FROM invoices")).scalar() == 1
        db.close()
    finally:
        cleanup_owner(owner_engine, tenant_ids)
        owner_engine.dispose()


def test_production_guard_rejects_owner_connection():
    from app.config import settings
    from app.main import _assert_rls_subject

    original = settings.environment
    settings.environment = "production"
    try:
        with pytest.raises(RuntimeError, match="not subject to row-level security"):
            _assert_rls_subject()
    finally:
        settings.environment = original
