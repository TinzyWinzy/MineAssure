"""Enterprise assurance schema: idempotency, outbox, work types, exploration traceability, value outcomes, IC reports, entitlements, webhooks.

All changes are strictly additive and backward-compatible. Existing historical
records remain untouched.
"""

import sqlalchemy as sa

from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

RLS_ORG_TABLES = (
    "idempotency_records",
    "outbox_events",
    "work_type_configs",
    "projects",
    "exploration_programmes",
    "geological_targets",
    "drillholes",
    "value_outcomes",
    "ic_reports",
    "tenant_entitlements",
    "webhook_subscriptions",
)


def _enable_rls(table: str) -> None:
    op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON public.{table}
          USING (public.app_tenant_visible(org_id))
          WITH CHECK (public.app_tenant_visible(org_id));
        """
    )
    op.execute(
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON public.{table} TO mineassure_app"
    )


def upgrade() -> None:
    # 1. Idempotency records (P0-001)
    op.create_table(
        "idempotency_records",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("site_id", sa.String(), nullable=True),
        sa.Column("actor_id", sa.String(), nullable=False),
        sa.Column("method", sa.String(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("idempotency_key", sa.String(), nullable=False),
        sa.Column("request_hash", sa.String(), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False, server_default="200"),
        sa.Column("response_json", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.String(), nullable=True),
        sa.Column("entity_id", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint(
            "org_id", "actor_id", "method", "path", "idempotency_key", name="uq_idempotency_scope"
        ),
    )
    op.create_index("ix_idempotency_records_org_id", "idempotency_records", ["org_id"])

    # 2. Transactional outbox (P0-001)
    op.create_table(
        "outbox_events",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("site_id", sa.String(), nullable=True),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("entity_type", sa.String(), nullable=False),
        sa.Column("entity_id", sa.String(), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("available_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_outbox_events_org_id", "outbox_events", ["org_id"])
    op.create_index("ix_outbox_events_status", "outbox_events", ["status"])

    # 3. Configurable work-type descriptions (P1-003)
    op.create_table(
        "work_type_configs",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("site_id", sa.String(), nullable=True),
        sa.Column("work_code", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("default_unit", sa.String(), nullable=True),
        sa.Column("category", sa.String(), nullable=True),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("org_id", "site_id", "work_code", name="uq_work_type_code"),
    )
    op.create_index("ix_work_type_configs_org_id", "work_type_configs", ["org_id"])

    # 4. Exploration programme cost traceability
    op.create_table(
        "projects",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("site_id", sa.String(), nullable=True),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("external_id", sa.String(), nullable=True),
        sa.Column("source_system", sa.String(), nullable=True),
        sa.Column("budget_amount", sa.Numeric(18, 2), nullable=True),
        sa.Column("currency", sa.String(), nullable=False, server_default="USD"),
        sa.Column("status", sa.String(), nullable=False, server_default="active"),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("id", "org_id", name="uq_projects_id_org"),
        sa.UniqueConstraint("org_id", "code", name="uq_projects_org_code"),
    )
    op.create_index("ix_projects_org_id", "projects", ["org_id"])

    op.create_table(
        "exploration_programmes",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("site_id", sa.String(), nullable=False),
        sa.Column("project_id", sa.String(), nullable=True),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("tenement", sa.String(), nullable=True),
        sa.Column("external_id", sa.String(), nullable=True),
        sa.Column("source_system", sa.String(), nullable=True),
        sa.Column("budget_amount", sa.Numeric(18, 2), nullable=True),
        sa.Column("currency", sa.String(), nullable=False, server_default="USD"),
        sa.Column("status", sa.String(), nullable=False, server_default="active"),
        sa.Column("start_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["site_id", "org_id"], ["sites.id", "sites.org_id"], name="fk_programmes_site_org"),
        sa.ForeignKeyConstraint(["project_id", "org_id"], ["projects.id", "projects.org_id"], name="fk_programmes_project_org"),
        sa.UniqueConstraint("id", "org_id", name="uq_exploration_programmes_id_org"),
        sa.UniqueConstraint("org_id", "site_id", "code", name="uq_programmes_site_code"),
    )
    op.create_index("ix_exploration_programmes_org_id", "exploration_programmes", ["org_id"])
    op.create_index("ix_exploration_programmes_site_id", "exploration_programmes", ["site_id"])

    op.create_table(
        "geological_targets",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("site_id", sa.String(), nullable=False),
        sa.Column("programme_id", sa.String(), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("external_id", sa.String(), nullable=True),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["programme_id", "org_id"], ["exploration_programmes.id", "exploration_programmes.org_id"], name="fk_targets_programme_org"),
        sa.UniqueConstraint("id", "org_id", name="uq_geological_targets_id_org"),
        sa.UniqueConstraint("programme_id", "code", name="uq_targets_programme_code"),
    )
    op.create_index("ix_geological_targets_org_id", "geological_targets", ["org_id"])

    op.create_table(
        "drillholes",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("site_id", sa.String(), nullable=False),
        sa.Column("programme_id", sa.String(), nullable=False),
        sa.Column("target_id", sa.String(), nullable=True),
        sa.Column("hole_id", sa.String(), nullable=False),
        sa.Column("external_id", sa.String(), nullable=True),
        sa.Column("source_system", sa.String(), nullable=True),
        sa.Column("planned_depth_m", sa.Numeric(18, 4), nullable=True),
        sa.Column("recorded_max_depth_m", sa.Numeric(18, 4), nullable=True),
        sa.Column("actual_drilled_m", sa.Numeric(18, 4), nullable=True),
        sa.Column("redrilled_m", sa.Numeric(18, 4), nullable=True),
        sa.Column("billable_m", sa.Numeric(18, 4), nullable=True),
        sa.Column("accepted_m", sa.Numeric(18, 4), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="planned"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["programme_id", "org_id"], ["exploration_programmes.id", "exploration_programmes.org_id"], name="fk_drillholes_programme_org"),
        sa.ForeignKeyConstraint(["target_id", "org_id"], ["geological_targets.id", "geological_targets.org_id"], name="fk_drillholes_target_org"),
        sa.UniqueConstraint("id", "org_id", name="uq_drillholes_id_org"),
        sa.UniqueConstraint("org_id", "site_id", "hole_id", name="uq_drillholes_site_hole"),
    )
    op.create_index("ix_drillholes_org_id", "drillholes", ["org_id"])
    op.create_index("ix_drillholes_programme_id", "drillholes", ["programme_id"])

    # Additive nullable links for traceability and evidence completeness
    op.add_column("reconciliation_line_results", sa.Column("evidence_status", sa.String(), nullable=True))
    op.add_column("work_records", sa.Column("drillhole_id", sa.String(), nullable=True))
    op.add_column("work_records", sa.Column("programme_id", sa.String(), nullable=True))
    op.add_column("work_records", sa.Column("evidence_version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("work_records", sa.Column("evidence_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("invoice_lines", sa.Column("drillhole_id", sa.String(), nullable=True))
    op.add_column("invoice_lines", sa.Column("programme_id", sa.String(), nullable=True))
    op.add_column("invoice_lines", sa.Column("external_record_id", sa.String(), nullable=True))
    op.add_column("work_packages", sa.Column("programme_id", sa.String(), nullable=True))
    op.add_column("work_packages", sa.Column("external_id", sa.String(), nullable=True))

    # 5. Commercial value & verified financial outcomes
    op.create_table(
        "value_outcomes",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("site_id", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", sa.String(), nullable=False, server_default="USD"),
        sa.Column("invoice_line_id", sa.String(), nullable=True),
        sa.Column("run_id", sa.String(), nullable=True),
        sa.Column("dispute_id", sa.String(), nullable=True),
        sa.Column("reversal_id", sa.String(), nullable=True),
        sa.Column("reference_code", sa.String(), nullable=True),
        sa.Column("evidence_notes", sa.Text(), nullable=False),
        sa.Column("review_time_minutes", sa.Integer(), nullable=True),
        sa.Column("baseline_minutes", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="recorded"),
        sa.Column("recorded_by", sa.String(), nullable=False),
        sa.Column("confirmed_by", sa.String(), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["site_id", "org_id"], ["sites.id", "sites.org_id"], name="fk_value_outcomes_site_org"),
    )
    op.create_index("ix_value_outcomes_org_id", "value_outcomes", ["org_id"])
    op.create_index("ix_value_outcomes_category", "value_outcomes", ["category"])

    # 6. Frozen Investment Committee reports
    op.create_table(
        "ic_reports",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("site_id", sa.String(), nullable=False),
        sa.Column("project_id", sa.String(), nullable=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("currency", sa.String(), nullable=False, server_default="USD"),
        sa.Column("prior_report_id", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="frozen"),
        sa.Column("snapshot_json", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("frozen_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["site_id", "org_id"], ["sites.id", "sites.org_id"], name="fk_ic_reports_site_org"),
    )
    op.create_index("ix_ic_reports_org_id", "ic_reports", ["org_id"])

    # 7. Licensing entitlements
    op.create_table(
        "tenant_entitlements",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("max_projects", sa.Integer(), nullable=True),
        sa.Column("max_users", sa.Integer(), nullable=True),
        sa.Column("max_monthly_transactions", sa.Integer(), nullable=True),
        sa.Column("enabled_modules_json", sa.Text(), nullable=False, server_default='["core"]'),
        sa.Column("support_tier", sa.String(), nullable=False, server_default="pilot"),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("evaluation_only", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("read_only_on_expiry", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("deployment_rights", sa.String(), nullable=False, server_default="hosted_demo"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("updated_by", sa.String(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("org_id", name="uq_tenant_entitlements_org"),
    )
    op.create_index("ix_tenant_entitlements_org_id", "tenant_entitlements", ["org_id"])

    # 8. Controlled webhook subscriptions (external interoperability)
    op.create_table(
        "webhook_subscriptions",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("site_id", sa.String(), nullable=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("target_url", sa.String(), nullable=False),
        sa.Column("event_types_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("signing_secret_encrypted", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_webhook_subscriptions_org_id", "webhook_subscriptions", ["org_id"])

    for table in RLS_ORG_TABLES:
        _enable_rls(table)


def downgrade() -> None:
    for table in reversed(RLS_ORG_TABLES):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON public.{table}")
        op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")
        op.drop_table(table)
    op.drop_column("work_packages", "external_id")
    op.drop_column("work_packages", "programme_id")
    op.drop_column("invoice_lines", "external_record_id")
    op.drop_column("invoice_lines", "programme_id")
    op.drop_column("invoice_lines", "drillhole_id")
    op.drop_column("work_records", "evidence_expires_at")
    op.drop_column("work_records", "evidence_version")
    op.drop_column("work_records", "programme_id")
    op.drop_column("work_records", "drillhole_id")
    op.drop_column("reconciliation_line_results", "evidence_status")
