"""Statutory impact review tasks and obligation review timestamps."""

import sqlalchemy as sa

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "regulatory_obligations",
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "impact_review_tasks",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False
        ),
        sa.Column("site_id", sa.String(), nullable=True),
        sa.Column("statutory_instrument_id", sa.String(), nullable=False),
        sa.Column("superseded_instrument_id", sa.String(), nullable=True),
        sa.Column(
            "obligation_id",
            sa.String(),
            sa.ForeignKey("regulatory_obligations.id"),
            nullable=True,
        ),
        sa.Column("contract_id", sa.String(), nullable=True),
        sa.Column(
            "finding_id", sa.String(), sa.ForeignKey("findings.id"), nullable=True
        ),
        sa.Column("subject_type", sa.String(), nullable=False),
        sa.Column("subject_id", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="open"),
        sa.Column("assignee_user_id", sa.String(), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_notes", sa.Text(), nullable=True),
        sa.Column("completed_by", sa.String(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dedupe_key", sa.String(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_impact_tasks_site_org",
        ),
        sa.ForeignKeyConstraint(
            ["statutory_instrument_id", "org_id"],
            ["statutory_instruments.id", "statutory_instruments.org_id"],
            name="fk_impact_tasks_si_org",
        ),
        sa.UniqueConstraint("id", "org_id", name="uq_impact_review_tasks_id_org"),
        sa.UniqueConstraint("org_id", "dedupe_key", name="uq_impact_tasks_dedupe"),
    )
    for column in (
        "org_id",
        "site_id",
        "statutory_instrument_id",
        "subject_type",
        "subject_id",
        "status",
        "assignee_user_id",
        "created_by",
    ):
        op.create_index(
            f"ix_impact_review_tasks_{column}", "impact_review_tasks", [column]
        )
    op.create_index(
        "ix_impact_review_tasks_superseded_instrument_id",
        "impact_review_tasks",
        ["superseded_instrument_id"],
    )
    op.create_index(
        "ix_impact_review_tasks_obligation_id", "impact_review_tasks", ["obligation_id"]
    )
    op.create_index(
        "ix_impact_review_tasks_contract_id", "impact_review_tasks", ["contract_id"]
    )
    op.create_index(
        "ix_impact_review_tasks_finding_id", "impact_review_tasks", ["finding_id"]
    )

    op.execute("ALTER TABLE public.impact_review_tasks ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON public.impact_review_tasks
          USING (public.app_tenant_visible(org_id))
          WITH CHECK (public.app_tenant_visible(org_id));
        """
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON public.impact_review_tasks TO mineassure_app"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON public.impact_review_tasks")
    op.execute("ALTER TABLE public.impact_review_tasks DISABLE ROW LEVEL SECURITY")
    op.drop_table("impact_review_tasks")
    op.drop_column("regulatory_obligations", "last_reviewed_at")
