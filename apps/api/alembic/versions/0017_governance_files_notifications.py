"""Governance attachments, notifications and approval policy.

Adds scan provenance to evidence files and creates governance attachments,
in app notifications and approval policies with tenant row level security.
Attachment bytes live in object storage and are scanned before storage.
"""

import sqlalchemy as sa

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

TABLES = ("governance_attachments", "notifications", "approval_policies")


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
    op.create_unique_constraint(
        "uq_evidence_files_id_org", "evidence_files", ["id", "org_id"]
    )
    for column, kind in (
        ("scan_status", sa.String()),
        ("scan_engine", sa.String()),
        ("scan_detail", sa.String()),
        ("scan_signature", sa.String()),
    ):
        op.add_column("evidence_files", sa.Column(column, kind, nullable=True))
    op.add_column(
        "evidence_files",
        sa.Column("scan_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_evidence_files_scan_status", "evidence_files", ["scan_status"])

    op.create_table(
        "governance_attachments",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False
        ),
        sa.Column("site_id", sa.String(), nullable=False),
        sa.Column("entity_type", sa.String(), nullable=False),
        sa.Column("entity_id", sa.String(), nullable=False),
        sa.Column("evidence_file_id", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=False, server_default="supporting"),
        sa.Column("uploaded_by", sa.String(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["evidence_file_id", "org_id"],
            ["evidence_files.id", "evidence_files.org_id"],
            name="fk_governance_attachments_file_org",
        ),
        sa.ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_governance_attachments_site_org",
        ),
        sa.UniqueConstraint("id", "org_id", name="uq_governance_attachments_id_org"),
    )
    op.create_table(
        "notifications",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False
        ),
        sa.Column("site_id", sa.String(), nullable=True),
        sa.Column("recipient_user_id", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("entity_type", sa.String(), nullable=True),
        sa.Column("entity_id", sa.String(), nullable=True),
        sa.Column("link_path", sa.String(), nullable=True),
        sa.Column("dedupe_key", sa.String(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_notifications_site_org",
        ),
        sa.UniqueConstraint("org_id", "dedupe_key", name="uq_notifications_dedupe"),
    )
    op.create_table(
        "approval_policies",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False
        ),
        sa.Column("site_id", sa.String(), nullable=False),
        sa.Column("change_threshold_amount", sa.Numeric(18, 6), nullable=True),
        sa.Column("threshold_currency", sa.String(), nullable=True),
        sa.Column(
            "senior_approval_required_above_threshold",
            sa.Boolean(),
            nullable=False,
            server_default="false",
        ),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_by", sa.String(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_approval_policies_site_org",
        ),
        sa.UniqueConstraint("org_id", "site_id", name="uq_approval_policy_site"),
    )
    index_columns = {
        "governance_attachments": ("org_id", "site_id", "entity_type", "entity_id"),
        "notifications": (
            "org_id",
            "site_id",
            "entity_type",
            "entity_id",
            "recipient_user_id",
            "kind",
        ),
        "approval_policies": ("org_id", "site_id"),
    }
    for table, columns in index_columns.items():
        for column in columns:
            op.create_index(f"ix_{table}_{column}", table, [column])
    op.create_index(
        "ix_governance_attachments_evidence_file_id",
        "governance_attachments",
        ["evidence_file_id"],
    )
    op.create_index(
        "ix_governance_attachments_uploaded_by",
        "governance_attachments",
        ["uploaded_by"],
    )
    for table in TABLES:
        _enable_rls(table)


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON public.{table}")
        op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")
        op.drop_table(table)
    op.drop_index("ix_evidence_files_scan_status", table_name="evidence_files")
    for column in (
        "scan_at",
        "scan_signature",
        "scan_detail",
        "scan_engine",
        "scan_status",
    ):
        op.drop_column("evidence_files", column)
    op.drop_constraint("uq_evidence_files_id_org", "evidence_files", type_="unique")
