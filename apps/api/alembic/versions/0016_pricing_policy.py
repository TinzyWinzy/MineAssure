"""Contract lifecycle, tax basis and evidence categories.

Adds lifecycle_status, tax_treatment and tax_rate_percent to contract
versions, plus evidence_category to work records. Existing approved
versions backfill to active lifecycle. Tax fields default to no tax
treatment so historical behaviour is unchanged.
"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "contract_versions",
        sa.Column(
            "lifecycle_status", sa.String(), nullable=False, server_default="draft"
        ),
    )
    op.add_column(
        "contract_versions",
        sa.Column("tax_treatment", sa.String(), nullable=False, server_default="none"),
    )
    op.add_column(
        "contract_versions",
        sa.Column(
            "tax_rate_percent", sa.Numeric(9, 4), nullable=False, server_default="0"
        ),
    )
    op.execute(
        """
        UPDATE contract_versions
        SET lifecycle_status = CASE WHEN status = 'approved' THEN 'active' ELSE 'draft' END
        """
    )
    op.create_index(
        "ix_contract_versions_lifecycle_status",
        "contract_versions",
        ["lifecycle_status"],
    )
    op.add_column(
        "work_records",
        sa.Column(
            "evidence_category",
            sa.String(),
            nullable=False,
            server_default="operational_record",
        ),
    )
    op.create_index(
        "ix_work_records_evidence_category", "work_records", ["evidence_category"]
    )


def downgrade() -> None:
    op.drop_index("ix_work_records_evidence_category", table_name="work_records")
    op.drop_column("work_records", "evidence_category")
    op.drop_index(
        "ix_contract_versions_lifecycle_status", table_name="contract_versions"
    )
    op.drop_column("contract_versions", "tax_rate_percent")
    op.drop_column("contract_versions", "tax_treatment")
    op.drop_column("contract_versions", "lifecycle_status")
