"""PRD v1 governance workflows and statutory reference register.

Creates change requests, clarification requests, statutory instruments and
regulatory obligations with tenant row-level security. A change request
changes no contract baseline until its implemented transition creates a new
approved version. A statutory instrument is a reference record with human
applicability review and no system compliance conclusion.
"""

import sqlalchemy as sa

from alembic import op

revision = "0014"
down_revision = "e465d5a5ac99"
branch_labels = None
depends_on = None

TABLES = (
    "change_requests",
    "clarification_requests",
    "statutory_instruments",
    "regulatory_obligations",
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
    op.create_table(
        "change_requests",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False
        ),
        sa.Column("site_id", sa.String(), nullable=False),
        sa.Column("contract_id", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=False, server_default="scope"),
        sa.Column("status", sa.String(), nullable=False, server_default="draft"),
        sa.Column("current_state", sa.Text(), nullable=False),
        sa.Column("proposed_change", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("urgency", sa.String(), nullable=False, server_default="normal"),
        sa.Column("requested_effective_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cost_impact_amount", sa.Numeric(18, 6), nullable=True),
        sa.Column("cost_currency", sa.String(), nullable=True),
        sa.Column("quantity_delta", sa.Numeric(18, 6), nullable=True),
        sa.Column("affected_work_code", sa.String(), nullable=True),
        sa.Column("rate_delta", sa.Numeric(18, 6), nullable=True),
        sa.Column("schedule_impact", sa.Text(), nullable=True),
        sa.Column("technical_impact", sa.Text(), nullable=True),
        sa.Column("safety_impact", sa.Text(), nullable=True),
        sa.Column("environment_impact", sa.Text(), nullable=True),
        sa.Column("operational_impact", sa.Text(), nullable=True),
        sa.Column("regulatory_impact", sa.Text(), nullable=True),
        sa.Column("risk_assessment", sa.Text(), nullable=True),
        sa.Column("alternatives", sa.Text(), nullable=True),
        sa.Column("implementation_plan", sa.Text(), nullable=True),
        sa.Column("rollback_plan", sa.Text(), nullable=True),
        sa.Column("supporting_document_refs", sa.Text(), nullable=True),
        sa.Column("requester_id", sa.String(), nullable=False),
        sa.Column("assigned_reviewer_id", sa.String(), nullable=True),
        sa.Column("decision_by", sa.String(), nullable=True),
        sa.Column("decision_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_notes", sa.Text(), nullable=True),
        sa.Column(
            "variation_id",
            sa.String(),
            sa.ForeignKey("contract_variations.id"),
            nullable=True,
        ),
        sa.Column(
            "resulting_version_id",
            sa.String(),
            sa.ForeignKey("contract_versions.id"),
            nullable=True,
        ),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_change_requests_site_org",
        ),
        sa.ForeignKeyConstraint(
            ["contract_id", "org_id"],
            ["contracts.id", "contracts.org_id"],
            name="fk_change_requests_contract_org",
        ),
        sa.UniqueConstraint("id", "org_id", name="uq_change_requests_id_org"),
    )
    op.create_table(
        "statutory_instruments",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False
        ),
        sa.Column("site_id", sa.String(), nullable=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("si_number", sa.String(), nullable=False),
        sa.Column("si_year", sa.Integer(), nullable=False),
        sa.Column("issuing_authority", sa.String(), nullable=False),
        sa.Column("enabling_act", sa.String(), nullable=True),
        sa.Column("publication_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("effective_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="unknown"),
        sa.Column(
            "verification_status",
            sa.String(),
            nullable=False,
            server_default="user_uploaded_unverified",
        ),
        sa.Column("source_url", sa.String(), nullable=True),
        sa.Column("source_file_ref", sa.String(), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_verified_by", sa.String(), nullable=True),
        sa.Column("source_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("language", sa.String(), nullable=False, server_default="en"),
        sa.Column("document_version", sa.String(), nullable=False, server_default="1"),
        sa.Column("tags", sa.Text(), nullable=True),
        sa.Column(
            "supersedes_id",
            sa.String(),
            sa.ForeignKey("statutory_instruments.id"),
            nullable=True,
        ),
        sa.Column("relationship_type", sa.String(), nullable=True),
        sa.Column(
            "applicability_status",
            sa.String(),
            nullable=False,
            server_default="not_assessed",
        ),
        sa.Column("applicability_reviewer_id", sa.String(), nullable=True),
        sa.Column("applicability_rationale", sa.Text(), nullable=True),
        sa.Column(
            "applicability_reviewed_at", sa.DateTime(timezone=True), nullable=True
        ),
        sa.Column("registered_by", sa.String(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_statutory_instruments_site_org",
        ),
        sa.UniqueConstraint("id", "org_id", name="uq_statutory_instruments_id_org"),
    )
    op.create_table(
        "clarification_requests",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False
        ),
        sa.Column("site_id", sa.String(), nullable=False),
        sa.Column("contract_id", sa.String(), nullable=True),
        sa.Column(
            "invoice_line_id",
            sa.String(),
            sa.ForeignKey("invoice_lines.id"),
            nullable=True,
        ),
        sa.Column(
            "finding_id", sa.String(), sa.ForeignKey("findings.id"), nullable=True
        ),
        sa.Column(
            "work_record_id",
            sa.String(),
            sa.ForeignKey("work_records.id"),
            nullable=True,
        ),
        sa.Column("statutory_instrument_id", sa.String(), nullable=True),
        sa.Column(
            "linked_change_request_id",
            sa.String(),
            sa.ForeignKey("change_requests.id"),
            nullable=True,
        ),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column(
            "category",
            sa.String(),
            nullable=False,
            server_default="contract_interpretation",
        ),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("context", sa.Text(), nullable=True),
        sa.Column("clause_reference", sa.Text(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="draft"),
        sa.Column("priority", sa.String(), nullable=False, server_default="normal"),
        sa.Column("operational_impact", sa.Text(), nullable=True),
        sa.Column("financial_impact_amount", sa.Numeric(18, 6), nullable=True),
        sa.Column("requester_id", sa.String(), nullable=False),
        sa.Column("assigned_to_id", sa.String(), nullable=True),
        sa.Column("responder_id", sa.String(), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("response", sa.Text(), nullable=True),
        sa.Column("response_document_refs", sa.Text(), nullable=True),
        sa.Column("resolution_summary", sa.Text(), nullable=True),
        sa.Column("resolved_by", sa.String(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_clarification_requests_site_org",
        ),
        sa.ForeignKeyConstraint(
            ["contract_id", "org_id"],
            ["contracts.id", "contracts.org_id"],
            name="fk_clarifications_contract_org",
        ),
        sa.ForeignKeyConstraint(
            ["statutory_instrument_id", "org_id"],
            ["statutory_instruments.id", "statutory_instruments.org_id"],
            name="fk_clarifications_si_org",
        ),
        sa.UniqueConstraint("id", "org_id", name="uq_clarification_requests_id_org"),
    )
    op.create_table(
        "regulatory_obligations",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "org_id", sa.String(), sa.ForeignKey("organisations.id"), nullable=False
        ),
        sa.Column("site_id", sa.String(), nullable=True),
        sa.Column("statutory_instrument_id", sa.String(), nullable=False),
        sa.Column("provision_ref", sa.String(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("responsible_owner_id", sa.String(), nullable=True),
        sa.Column("control_owner_id", sa.String(), nullable=True),
        sa.Column("activity", sa.String(), nullable=True),
        sa.Column("contractor_id", sa.String(), nullable=True),
        sa.Column("asset_ref", sa.String(), nullable=True),
        sa.Column("required_evidence", sa.Text(), nullable=True),
        sa.Column("review_frequency_days", sa.Integer(), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="open"),
        sa.Column(
            "evidence_status", sa.String(), nullable=False, server_default="not_started"
        ),
        sa.Column("evidence_refs", sa.Text(), nullable=True),
        sa.Column(
            "impact_review_required",
            sa.Boolean(),
            nullable=False,
            server_default="false",
        ),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["statutory_instrument_id", "org_id"],
            ["statutory_instruments.id", "statutory_instruments.org_id"],
            name="fk_obligations_si_org",
        ),
        sa.ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_obligations_site_org",
        ),
        sa.ForeignKeyConstraint(
            ["contractor_id", "org_id"],
            ["contractors.id", "contractors.org_id"],
            name="fk_obligations_contractor_org",
        ),
    )

    for table in TABLES:
        for column in ("org_id", "site_id", "status"):
            op.create_index(f"ix_{table}_{column}", table, [column])
    op.create_index(
        "ix_change_requests_contract_id", "change_requests", ["contract_id"]
    )
    op.create_index(
        "ix_change_requests_requester_id", "change_requests", ["requester_id"]
    )
    op.create_index(
        "ix_clarification_requests_contract_id",
        "clarification_requests",
        ["contract_id"],
    )
    op.create_index(
        "ix_clarification_requests_assigned_to_id",
        "clarification_requests",
        ["assigned_to_id"],
    )
    op.create_index(
        "ix_statutory_instruments_si_number", "statutory_instruments", ["si_number"]
    )
    op.create_index(
        "ix_statutory_instruments_si_year", "statutory_instruments", ["si_year"]
    )
    op.create_index(
        "ix_statutory_instruments_applicability_status",
        "statutory_instruments",
        ["applicability_status"],
    )
    op.create_index(
        "ix_statutory_instruments_verification_status",
        "statutory_instruments",
        ["verification_status"],
    )
    op.create_index(
        "ix_statutory_instruments_supersedes_id",
        "statutory_instruments",
        ["supersedes_id"],
    )
    op.create_index(
        "ix_regulatory_obligations_statutory_instrument_id",
        "regulatory_obligations",
        ["statutory_instrument_id"],
    )
    op.create_index(
        "ix_regulatory_obligations_evidence_status",
        "regulatory_obligations",
        ["evidence_status"],
    )
    op.create_index(
        "ix_statutory_instruments_registered_by",
        "statutory_instruments",
        ["registered_by"],
    )
    op.create_index(
        "ix_change_requests_variation_id", "change_requests", ["variation_id"]
    )
    op.create_index(
        "ix_change_requests_resulting_version_id",
        "change_requests",
        ["resulting_version_id"],
    )
    op.create_index(
        "ix_clarification_requests_invoice_line_id",
        "clarification_requests",
        ["invoice_line_id"],
    )
    op.create_index(
        "ix_clarification_requests_finding_id",
        "clarification_requests",
        ["finding_id"],
    )
    op.create_index(
        "ix_clarification_requests_work_record_id",
        "clarification_requests",
        ["work_record_id"],
    )
    op.create_index(
        "ix_clarification_requests_statutory_instrument_id",
        "clarification_requests",
        ["statutory_instrument_id"],
    )
    op.create_index(
        "ix_clarification_requests_linked_change_request_id",
        "clarification_requests",
        ["linked_change_request_id"],
    )
    op.create_index(
        "ix_clarification_requests_requester_id",
        "clarification_requests",
        ["requester_id"],
    )
    op.create_index(
        "ix_regulatory_obligations_contractor_id",
        "regulatory_obligations",
        ["contractor_id"],
    )
    op.create_index(
        "ix_regulatory_obligations_responsible_owner_id",
        "regulatory_obligations",
        ["responsible_owner_id"],
    )
    op.create_index(
        "ix_regulatory_obligations_control_owner_id",
        "regulatory_obligations",
        ["control_owner_id"],
    )
    op.create_index(
        "ix_regulatory_obligations_created_by",
        "regulatory_obligations",
        ["created_by"],
    )

    for table in TABLES:
        _enable_rls(table)


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON public.{table}")
        op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")
    op.drop_table("regulatory_obligations")
    op.drop_table("clarification_requests")
    op.drop_table("statutory_instruments")
    op.drop_table("change_requests")
