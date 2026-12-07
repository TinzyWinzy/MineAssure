"""Append only approval reversals.

Creates the reversals table and applies the same tenant row-level security
policy used by migration 0011. A reversal references an approval and is decided
by a distinct finance actor. The original approval and export stay untouched.
"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reversals",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False
        ),
        sa.Column("site_id", sa.String(), sa.ForeignKey("sites.id"), nullable=False),
        sa.Column(
            "approval_id", sa.String(), sa.ForeignKey("approvals.id"), nullable=False
        ),
        sa.Column("amount", sa.Numeric(18, 6), nullable=False),
        sa.Column("currency", sa.String(), nullable=False, server_default="USD"),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="requested"),
        sa.Column("requested_by", sa.String(), nullable=False),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
        sa.Column("decided_by", sa.String(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("attestation_hash", sa.String(), nullable=True),
        sa.Column("signature", sa.Text(), nullable=True),
        sa.Column(
            "signer_key_id",
            sa.String(),
            sa.ForeignKey("user_signing_keys.id"),
            nullable=True,
        ),
    )
    op.create_index("ix_reversals_org_id", "reversals", ["org_id"])
    op.create_index("ix_reversals_site_id", "reversals", ["site_id"])
    op.create_index("ix_reversals_approval_id", "reversals", ["approval_id"])

    op.execute("ALTER TABLE public.reversals ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON public.reversals
          USING (public.app_tenant_visible(org_id))
          WITH CHECK (public.app_tenant_visible(org_id));
        """
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON public.reversals TO mineassure_app"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON public.reversals")
    op.execute("ALTER TABLE public.reversals DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_reversals_approval_id", table_name="reversals")
    op.drop_index("ix_reversals_site_id", table_name="reversals")
    op.drop_index("ix_reversals_org_id", table_name="reversals")
    op.drop_table("reversals")
