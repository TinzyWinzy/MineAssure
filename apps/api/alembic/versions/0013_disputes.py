"""Contractor disputes against invoice lines.

Creates the disputes table and applies the tenant row-level security policy
used by migration 0011. A dispute is a record of disagreement and resolution,
it never changes an approved amount by itself.
"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "disputes",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False
        ),
        sa.Column("site_id", sa.String(), sa.ForeignKey("sites.id"), nullable=False),
        sa.Column(
            "invoice_line_id",
            sa.String(),
            sa.ForeignKey("invoice_lines.id"),
            nullable=False,
        ),
        sa.Column("counterparty", sa.String(), nullable=False),
        sa.Column("grounds", sa.Text(), nullable=False),
        sa.Column("amount", sa.Numeric(18, 6), nullable=False),
        sa.Column("currency", sa.String(), nullable=False, server_default="USD"),
        sa.Column("status", sa.String(), nullable=False, server_default="open"),
        sa.Column("resolution", sa.Text(), nullable=True),
        sa.Column("opened_by", sa.String(), nullable=False),
        sa.Column(
            "opened_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "revision", sa.Integer(), nullable=False, server_default="1"
        ),
    )
    op.create_index("ix_disputes_org_id", "disputes", ["org_id"])
    op.create_index("ix_disputes_site_id", "disputes", ["site_id"])
    op.create_index("ix_disputes_invoice_line_id", "disputes", ["invoice_line_id"])

    op.execute("ALTER TABLE public.disputes ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON public.disputes
          USING (public.app_tenant_visible(org_id))
          WITH CHECK (public.app_tenant_visible(org_id));
        """
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON public.disputes TO mineassure_app"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON public.disputes")
    op.execute("ALTER TABLE public.disputes DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_disputes_invoice_line_id", table_name="disputes")
    op.drop_index("ix_disputes_site_id", table_name="disputes")
    op.drop_index("ix_disputes_org_id", table_name="disputes")
    op.drop_table("disputes")
