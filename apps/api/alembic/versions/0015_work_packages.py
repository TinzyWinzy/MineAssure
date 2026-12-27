"""Work packages and richer field evidence provenance.

Creates measurable planned scope under a contract and adds optional field
context to work records. Planned quantity is planning data and does not
price invoices. Coordinates are supporting evidence only and never prove
quantity by themselves.
"""

import sqlalchemy as sa

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "work_packages",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False
        ),
        sa.Column("site_id", sa.String(), nullable=False),
        sa.Column("contract_id", sa.String(), nullable=False),
        sa.Column("contractor_id", sa.String(), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("unit", sa.String(), nullable=False),
        sa.Column("planned_quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("planned_start_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("planned_end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("required_evidence", sa.Text(), nullable=True),
        sa.Column("verifier_user_id", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="planned"),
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
            name="fk_work_packages_site_org",
        ),
        sa.ForeignKeyConstraint(
            ["contract_id", "org_id"],
            ["contracts.id", "contracts.org_id"],
            name="fk_work_packages_contract_org",
        ),
        sa.ForeignKeyConstraint(
            ["contractor_id", "org_id"],
            ["contractors.id", "contractors.org_id"],
            name="fk_work_packages_contractor_org",
        ),
        sa.UniqueConstraint("id", "org_id", name="uq_work_packages_id_org"),
        sa.UniqueConstraint(
            "contract_id", "code", name="uq_work_package_contract_code"
        ),
    )
    for column in (
        "org_id",
        "site_id",
        "contract_id",
        "contractor_id",
        "code",
        "status",
        "verifier_user_id",
        "created_by",
    ):
        op.create_index(f"ix_work_packages_{column}", "work_packages", [column])

    op.execute("ALTER TABLE public.work_packages ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON public.work_packages
          USING (public.app_tenant_visible(org_id))
          WITH CHECK (public.app_tenant_visible(org_id));
        """
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON public.work_packages TO mineassure_app"
    )

    op.add_column(
        "work_records", sa.Column("work_package_id", sa.String(), nullable=True)
    )
    op.add_column("work_records", sa.Column("location_ref", sa.String(), nullable=True))
    op.add_column(
        "work_records", sa.Column("equipment_ref", sa.String(), nullable=True)
    )
    op.add_column("work_records", sa.Column("operator_ref", sa.String(), nullable=True))
    op.add_column("work_records", sa.Column("notes", sa.Text(), nullable=True))
    op.add_column(
        "work_records",
        sa.Column(
            "source_type",
            sa.String(),
            nullable=False,
            server_default="contractor_reported",
        ),
    )
    op.add_column(
        "work_records", sa.Column("source_system", sa.String(), nullable=True)
    )
    op.add_column(
        "work_records", sa.Column("source_record_id", sa.String(), nullable=True)
    )
    op.add_column(
        "work_records", sa.Column("gps_latitude", sa.Numeric(10, 7), nullable=True)
    )
    op.add_column(
        "work_records", sa.Column("gps_longitude", sa.Numeric(11, 7), nullable=True)
    )
    op.create_index(
        "ix_work_records_work_package_id", "work_records", ["work_package_id"]
    )
    op.create_foreign_key(
        "fk_work_records_package_org",
        "work_records",
        "work_packages",
        ["work_package_id", "org_id"],
        ["id", "org_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_work_records_package_org", "work_records", type_="foreignkey"
    )
    op.drop_index("ix_work_records_work_package_id", table_name="work_records")
    for column in (
        "gps_longitude",
        "gps_latitude",
        "source_record_id",
        "source_system",
        "source_type",
        "notes",
        "operator_ref",
        "equipment_ref",
        "location_ref",
        "work_package_id",
    ):
        op.drop_column("work_records", column)
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON public.work_packages")
    op.execute("ALTER TABLE public.work_packages DISABLE ROW LEVEL SECURITY")
    op.drop_table("work_packages")
