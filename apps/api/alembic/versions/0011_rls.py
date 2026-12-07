"""Row-level tenant isolation via org_id policies.

Creates the ``mineassure_app`` database role (no password; operations sets it
before production use), grants it table privileges, enables row-level security
(without FORCE so the table owner -- local dev, migrations, seed and worker --
keep their current behaviour) and installs tenant isolation policies on every
org-scoped table.

Policies are expressed through the :func:`app_tenant_visible` helper so the
same rule is applied consistently:

* when ``app.current_org_id`` is set (after :func:`app.services.access.scope`),
  only rows whose ``org_id`` matches are visible -- strict per-request scoping;
* otherwise, when ``app.current_user_id`` is set (after authentication), rows
  are visible only if the user holds a membership in the row's organisation --
  this lets ``entity_scope(db, user, db.get(Model, id))`` detail routes fetch
  a row before ``scope()`` narrows the request to one organisation;
* with neither GUC set, no rows are visible (fail-closed).

Child tables that do not carry ``org_id`` are protected through their parent
with an ``EXISTS`` subquery, so a child row is visible only when its parent is
visible.

The role is cluster-level, so this migration is idempotent when it runs against
both ``mineassure`` and ``mineassure_test``. Downgrade removes policies,
disables RLS, revokes grants and drops the helper function (the role is left
in place because it is cluster-wide and may hold grants in another database).

Row-level security with user-settable GUCs is defence-in-depth against
application scoping bugs (a missing ``WHERE org_id`` clause); it is not a
boundary against an attacker who can run arbitrary SQL as ``mineassure_app``
and set the GUCs themselves. Production must connect as ``mineassure_app``
(see the startup guard in ``app/main.py``); the worker continues on an owner
URL because it claims jobs across tenants.
"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

ORG_TABLES = [
    "sites",
    "contractors",
    "contracts",
    "evidence_files",
    "work_records",
    "import_batches",
    "invoices",
    "reconciliation_runs",
    "cases",
    "audit_events",
    "export_batches",
    "job_runs",
]

# child_table: explicit EXISTS condition referencing its visible parent.
CHILD_CONDITIONS = {
    "contract_versions": (
        "EXISTS (SELECT 1 FROM public.contracts c "
        "WHERE c.id = contract_versions.contract_id "
        "AND public.app_tenant_visible(c.org_id))"
    ),
    "rate_lines": (
        "EXISTS (SELECT 1 FROM public.contract_versions cv "
        "JOIN public.contracts c ON c.id = cv.contract_id "
        "WHERE cv.id = rate_lines.contract_version_id "
        "AND public.app_tenant_visible(c.org_id))"
    ),
    "contract_variations": (
        "EXISTS (SELECT 1 FROM public.contracts c "
        "WHERE c.id = contract_variations.contract_id "
        "AND public.app_tenant_visible(c.org_id))"
    ),
    "invoice_lines": (
        "EXISTS (SELECT 1 FROM public.invoices i "
        "WHERE i.id = invoice_lines.invoice_id "
        "AND public.app_tenant_visible(i.org_id))"
    ),
    "reconciliation_line_results": (
        "EXISTS (SELECT 1 FROM public.reconciliation_runs r "
        "WHERE r.id = reconciliation_line_results.run_id "
        "AND public.app_tenant_visible(r.org_id))"
    ),
    "findings": (
        "EXISTS (SELECT 1 FROM public.reconciliation_runs r "
        "WHERE r.id = findings.run_id "
        "AND public.app_tenant_visible(r.org_id))"
    ),
    "approvals": (
        "EXISTS (SELECT 1 FROM public.reconciliation_runs r "
        "WHERE r.id = approvals.run_id "
        "AND public.app_tenant_visible(r.org_id))"
    ),
    "case_comments": (
        "EXISTS (SELECT 1 FROM public.cases c "
        "WHERE c.id = case_comments.case_id "
        "AND public.app_tenant_visible(c.org_id))"
    ),
    "export_lines": (
        "EXISTS (SELECT 1 FROM public.export_batches b "
        "WHERE b.id = export_lines.export_batch_id "
        "AND public.app_tenant_visible(b.org_id))"
    ),
    "evidence_allocations": (
        "EXISTS (SELECT 1 FROM public.work_records w "
        "WHERE w.id = evidence_allocations.work_record_id "
        "AND public.app_tenant_visible(w.org_id))"
    ),
}


def _visible_function() -> str:
    return """
CREATE OR REPLACE FUNCTION public.app_tenant_visible(p_org_id text)
RETURNS boolean
LANGUAGE sql
STABLE
AS $$
  SELECT CASE
    WHEN p_org_id IS NULL THEN false
    WHEN NULLIF(current_setting('app.current_org_id', true), '') IS NOT NULL
      THEN p_org_id = NULLIF(current_setting('app.current_org_id', true), '')
    WHEN NULLIF(current_setting('app.current_user_id', true), '') IS NOT NULL
      THEN p_org_id IN (
        SELECT m.org_id FROM public.memberships m
        WHERE m.user_id = NULLIF(current_setting('app.current_user_id', true), '')
      )
    ELSE false
  END;
$$;
"""


def upgrade() -> None:
    # 1. Role (cluster-level, idempotent). No password -- operations sets it
    #    before production. mineassure_app cannot connect by password auth
    #    until a password is set, so local dev/tests keep using the owner URL.
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mineassure_app') THEN
            CREATE ROLE mineassure_app LOGIN;
          END IF;
        END $$;
        """
    )

    # 2. Privileges. ALL TABLES covers memberships/users (read by auth and by
    #    the membership-fallback policy) plus every tenant table.
    op.execute("GRANT USAGE ON SCHEMA public TO mineassure_app")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO mineassure_app"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO mineassure_app"
    )

    # 3. Helper function.
    op.execute(_visible_function())
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.app_tenant_visible(text) TO mineassure_app"
    )

    # 4. Enable RLS without FORCE and install policies on org-scoped tables.
    for table in ORG_TABLES:
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
        condition = "public.app_tenant_visible(org_id)"
        op.execute(
            f"""
            CREATE POLICY tenant_isolation ON public.{table}
              USING ({condition})
              WITH CHECK ({condition});
            """
        )

    # 5. Child tables without org_id: enable RLS and protect through a visible
    #    parent with an EXISTS subquery.
    for table in CHILD_CONDITIONS:
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
    for table, condition in CHILD_CONDITIONS.items():
        op.execute(
            f"""
            CREATE POLICY tenant_isolation ON public.{table}
              USING ({condition})
              WITH CHECK ({condition});
            """
        )

    # NOTE: organisations, users, memberships, user_public_keys and
    # user_signing_keys are intentionally NOT RLS-protected (auth path reads
    # them before any tenant context exists, and signing keys are user-scoped).


def downgrade() -> None:
    for table in list(ORG_TABLES) + list(CHILD_CONDITIONS.keys()):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON public.{table}")
        op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")
    op.execute("DROP FUNCTION IF EXISTS public.app_tenant_visible(text)")
    op.execute(
        "REVOKE SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public FROM mineassure_app"
    )
    # The role is cluster-wide; do not drop it here (it may hold grants in
    # another database). Operations removes it when it is no longer needed.
