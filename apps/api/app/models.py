"""MineAssure domain models.

All monetary values are stored as PostgreSQL NUMERIC and handled as Python Decimal.
Never use float for financial business logic.
"""

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.sql import func

from app.db import Base


def _uuid() -> str:
    from app.ids import uuid7_str

    return uuid7_str()


# ---------------- Organisation / Site / Users ----------------


class Organisation(Base):
    __tablename__ = "organisations"
    id = Column(String, primary_key=True, default=_uuid)
    name = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Site(Base):
    __tablename__ = "sites"
    __table_args__ = (UniqueConstraint("id", "org_id", name="uq_sites_id_org"),)
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True, default=_uuid)
    email = Column(String, unique=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Membership(Base):
    __tablename__ = "memberships"
    id = Column(String, primary_key=True, default=_uuid)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    role = Column(String, nullable=False)
    site_id = Column(String, ForeignKey("sites.id"), nullable=True, index=True)
    __table_args__ = (
        UniqueConstraint("user_id", "org_id", "site_id", "role", name="uq_membership"),
    )


# ---------------- Contractors ----------------


class Contractor(Base):
    __tablename__ = "contractors"
    __table_args__ = (UniqueConstraint("id", "org_id", name="uq_contractors_id_org"),)
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    revision = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


# ---------------- Contracts ----------------


class Contract(Base):
    __tablename__ = "contracts"
    __table_args__ = (
        UniqueConstraint("id", "org_id", name="uq_contracts_id_org"),
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_contracts_site_org",
        ),
        ForeignKeyConstraint(
            ["contractor_id", "org_id"],
            ["contractors.id", "contractors.org_id"],
            name="fk_contracts_contractor_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, ForeignKey("sites.id"), nullable=False, index=True)
    contractor_id = Column(
        String, ForeignKey("contractors.id"), nullable=False, index=True
    )
    title = Column(String, nullable=False)
    revision = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ContractVersion(Base):
    __tablename__ = "contract_versions"
    id = Column(String, primary_key=True, default=_uuid)
    contract_id = Column(String, ForeignKey("contracts.id"), nullable=False, index=True)
    version_no = Column(Integer, nullable=False)
    status = Column(
        String, nullable=False, default="draft"
    )  # draft/approved/superseded
    effective_from = Column(DateTime(timezone=True), nullable=False)
    effective_to = Column(DateTime(timezone=True), nullable=True)
    currency = Column(String, nullable=False, default="USD")
    pricing_type = Column(String, nullable=False, default="hourly_hire")
    lifecycle_status = Column(String, nullable=False, default="draft", index=True)
    tax_treatment = Column(String, nullable=False, default="none")
    tax_rate_percent = Column(Numeric(9, 4), nullable=False, default=0)
    approved_by = Column(String, nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    content_hash = Column(String, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("contract_id", "version_no", name="uq_contract_version"),
    )


class RateLine(Base):
    __tablename__ = "rate_lines"
    id = Column(String, primary_key=True, default=_uuid)
    contract_version_id = Column(
        String, ForeignKey("contract_versions.id"), nullable=False, index=True
    )
    work_code = Column(String, nullable=False)
    unit = Column(String, nullable=False, default="hour")
    rate = Column(Numeric(18, 6), nullable=False)
    cap_hours = Column(Numeric(18, 6), nullable=True)
    minimum_hours = Column(Numeric(18, 6), nullable=True)
    standby_rate = Column(Numeric(18, 6), nullable=True)
    standby_explicit = Column(Boolean, default=False)
    minimum_explicit = Column(Boolean, default=False)
    effective_from = Column(DateTime(timezone=True), nullable=True)
    effective_to = Column(DateTime(timezone=True), nullable=True)


class ContractVariation(Base):
    __tablename__ = "contract_variations"
    id = Column(String, primary_key=True, default=_uuid)
    contract_id = Column(String, ForeignKey("contracts.id"), nullable=False, index=True)
    contract_version_id = Column(
        String, ForeignKey("contract_versions.id"), nullable=True
    )
    status = Column(String, nullable=False, default="draft")  # draft/approved
    description = Column(Text, nullable=True)
    rate_delta = Column(Numeric(18, 6), nullable=True)
    approved_by = Column(String, nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


# ---------------- Evidence ----------------


class EvidenceFile(Base):
    __tablename__ = "evidence_files"
    __table_args__ = (
        UniqueConstraint("id", "org_id", name="uq_evidence_files_id_org"),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, ForeignKey("sites.id"), nullable=True, index=True)
    uploader_id = Column(String, nullable=True)
    object_key = Column(String, nullable=False)
    filename = Column(String, nullable=False)
    mime_type = Column(String, nullable=True)
    size_bytes = Column(Integer, nullable=True)
    sha256 = Column(String, nullable=False)
    scan_status = Column(String, nullable=True, index=True)
    scan_engine = Column(String, nullable=True)
    scan_detail = Column(String, nullable=True)
    scan_signature = Column(String, nullable=True)
    scan_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class WorkRecord(Base):
    __tablename__ = "work_records"
    __table_args__ = (
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_work_records_site_org",
        ),
        ForeignKeyConstraint(
            ["contract_id", "org_id"],
            ["contracts.id", "contracts.org_id"],
            name="fk_work_records_contract_org",
        ),
        ForeignKeyConstraint(
            ["work_package_id", "org_id"],
            ["work_packages.id", "work_packages.org_id"],
            name="fk_work_records_package_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, ForeignKey("sites.id"), nullable=False, index=True)
    contractor_id = Column(
        String, ForeignKey("contractors.id"), nullable=True, index=True
    )
    contract_id = Column(String, ForeignKey("contracts.id"), nullable=True, index=True)
    work_code = Column(String, nullable=False)
    work_reference = Column(String, nullable=True, index=True)
    created_by = Column(String, nullable=True)
    revision = Column(Integer, nullable=False, default=1, server_default="1")
    import_batch_id = Column(
        String, ForeignKey("import_batches.id"), nullable=True, index=True
    )
    quantity = Column(Numeric(18, 6), nullable=False)
    unit = Column(String, nullable=False, default="hour")
    service_date = Column(DateTime(timezone=True), nullable=False, index=True)
    status = Column(
        String, nullable=False, default="imported"
    )  # imported/attested/rejected
    evidence_file_id = Column(String, ForeignKey("evidence_files.id"), nullable=True)
    attested_by = Column(String, nullable=True)
    attested_at = Column(DateTime(timezone=True), nullable=True)
    work_package_id = Column(String, nullable=True, index=True)
    location_ref = Column(String, nullable=True)
    equipment_ref = Column(String, nullable=True)
    operator_ref = Column(String, nullable=True)
    notes = Column(Text, nullable=True)
    source_type = Column(String, nullable=False, default="contractor_reported")
    evidence_category = Column(
        String, nullable=False, default="operational_record", index=True
    )
    source_system = Column(String, nullable=True)
    source_record_id = Column(String, nullable=True)
    gps_latitude = Column(Numeric(10, 7), nullable=True)
    gps_longitude = Column(Numeric(11, 7), nullable=True)
    drillhole_id = Column(String, nullable=True)
    programme_id = Column(String, nullable=True)
    evidence_version = Column(Integer, nullable=False, default=1, server_default="1")
    evidence_expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class WorkPackage(Base):
    """A measurable planned scope under one contract.

    Planned quantity is commercial planning data. It does not price an
    invoice by itself, because the applicable contract rate line and
    attested evidence still govern supported amounts.
    """

    __tablename__ = "work_packages"
    __table_args__ = (
        UniqueConstraint("id", "org_id", name="uq_work_packages_id_org"),
        UniqueConstraint("contract_id", "code", name="uq_work_package_contract_code"),
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_work_packages_site_org",
        ),
        ForeignKeyConstraint(
            ["contract_id", "org_id"],
            ["contracts.id", "contracts.org_id"],
            name="fk_work_packages_contract_org",
        ),
        ForeignKeyConstraint(
            ["contractor_id", "org_id"],
            ["contractors.id", "contractors.org_id"],
            name="fk_work_packages_contractor_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=False, index=True)
    contract_id = Column(String, nullable=False, index=True)
    contractor_id = Column(String, nullable=False, index=True)
    code = Column(String, nullable=False, index=True)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    unit = Column(String, nullable=False)
    planned_quantity = Column(Numeric(18, 6), nullable=False)
    planned_start_at = Column(DateTime(timezone=True), nullable=True)
    planned_end_at = Column(DateTime(timezone=True), nullable=True)
    required_evidence = Column(Text, nullable=True)
    verifier_user_id = Column(String, nullable=True, index=True)
    programme_id = Column(String, nullable=True)
    external_id = Column(String, nullable=True)
    status = Column(String, nullable=False, default="planned", index=True)
    revision = Column(Integer, nullable=False, default=1, server_default="1")
    created_by = Column(String, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class EvidenceAllocation(Base):
    __tablename__ = "evidence_allocations"
    id = Column(String, primary_key=True, default=_uuid)
    work_record_id = Column(
        String, ForeignKey("work_records.id"), nullable=False, index=True
    )
    invoice_line_id = Column(String, nullable=True, index=True)
    reconciliation_run_id = Column(String, nullable=True, index=True)
    quantity = Column(Numeric(18, 6), nullable=False)
    status = Column(
        String, nullable=False, default="reserved"
    )  # reserved/consumed/released
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    released_at = Column(DateTime(timezone=True), nullable=True)


# ---------------- Invoices ----------------


class ImportBatch(Base):
    __tablename__ = "import_batches"
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, ForeignKey("sites.id"), nullable=True, index=True)
    kind = Column(String, nullable=False)  # work/invoice
    filename = Column(String, nullable=False)
    sha256 = Column(String, nullable=False)
    status = Column(String, nullable=False, default="staged")
    source_text = Column(Text, nullable=True)
    source_bytes = Column(LargeBinary, nullable=True)
    mapping_json = Column(Text, nullable=True)
    normalized_json = Column(Text, nullable=True)
    errors_json = Column(Text, nullable=True)
    created_by = Column(String, nullable=True)
    purged_at = Column(DateTime(timezone=True), nullable=True)
    purged_by = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Invoice(Base):
    __tablename__ = "invoices"
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, ForeignKey("sites.id"), nullable=False, index=True)
    contractor_id = Column(
        String, ForeignKey("contractors.id"), nullable=True, index=True
    )
    contract_id = Column(String, ForeignKey("contracts.id"), nullable=True, index=True)
    supplier_invoice_no = Column(String, nullable=False)
    period_start = Column(DateTime(timezone=True), nullable=True)
    period_end = Column(DateTime(timezone=True), nullable=True)
    currency = Column(String, nullable=False, default="USD")
    status = Column(String, nullable=False, default="imported")
    fingerprint = Column(String, nullable=True, index=True)
    created_by = Column(String, nullable=True)
    revision = Column(Integer, nullable=False, default=1, server_default="1")
    import_batch_id = Column(String, ForeignKey("import_batches.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint(
            "org_id", "contractor_id", "supplier_invoice_no", name="uq_invoice_ref"
        ),
        UniqueConstraint("id", "org_id", name="uq_invoices_id_org"),
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_invoices_site_org",
        ),
        ForeignKeyConstraint(
            ["contract_id", "org_id"],
            ["contracts.id", "contracts.org_id"],
            name="fk_invoices_contract_org",
        ),
        ForeignKeyConstraint(
            ["contractor_id", "org_id"],
            ["contractors.id", "contractors.org_id"],
            name="fk_invoices_contractor_org",
        ),
    )


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"
    id = Column(String, primary_key=True, default=_uuid)
    invoice_id = Column(String, ForeignKey("invoices.id"), nullable=False, index=True)
    line_no = Column(Integer, nullable=False)
    work_code = Column(String, nullable=True)
    description = Column(Text, nullable=True)
    service_date = Column(DateTime(timezone=True), nullable=True, index=True)
    quantity = Column(Numeric(18, 6), nullable=False)
    unit = Column(String, nullable=False, default="hour")
    unit_price = Column(Numeric(18, 6), nullable=False)
    amount = Column(Numeric(18, 6), nullable=False)
    work_reference = Column(String, nullable=True)
    drillhole_id = Column(String, nullable=True)
    programme_id = Column(String, nullable=True)
    external_record_id = Column(String, nullable=True)


# ---------------- Reconciliation ----------------


class ReconciliationRun(Base):
    __tablename__ = "reconciliation_runs"
    __table_args__ = (
        UniqueConstraint("id", "org_id", name="uq_runs_id_org"),
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_runs_site_org",
        ),
        ForeignKeyConstraint(
            ["invoice_id", "org_id"],
            ["invoices.id", "invoices.org_id"],
            name="fk_runs_invoice_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, ForeignKey("sites.id"), nullable=False, index=True)
    invoice_id = Column(String, ForeignKey("invoices.id"), nullable=False, index=True)
    contract_version_id = Column(
        String, ForeignKey("contract_versions.id"), nullable=True
    )
    rule_set_version = Column(String, nullable=False, default="1.0")
    input_hash = Column(String, nullable=True)
    input_snapshot = Column(Text, nullable=True)
    created_by = Column(String, nullable=True)
    version = Column(Integer, nullable=False, default=1)
    idempotency_key = Column(String, nullable=True)
    status = Column(String, nullable=False, default="completed")
    started_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)
    is_current = Column(Boolean, default=True)


class ReconciliationLineResult(Base):
    __tablename__ = "reconciliation_line_results"
    id = Column(String, primary_key=True, default=_uuid)
    run_id = Column(
        String, ForeignKey("reconciliation_runs.id"), nullable=False, index=True
    )
    invoice_line_id = Column(
        String, ForeignKey("invoice_lines.id"), nullable=False, index=True
    )
    invoiced_amount = Column(Numeric(18, 6), nullable=False)
    supported_amount = Column(Numeric(18, 6), nullable=False, default=0)
    unverified_amount = Column(Numeric(18, 6), nullable=False, default=0)
    quantified_variance = Column(Numeric(18, 6), nullable=False, default=0)
    approved_amount = Column(Numeric(18, 6), nullable=False, default=0)
    explanation = Column(Text, nullable=True)
    evidence_refs = Column(Text, nullable=True)
    evidence_status = Column(String, nullable=True)


class Finding(Base):
    __tablename__ = "findings"
    id = Column(String, primary_key=True, default=_uuid)
    run_id = Column(
        String, ForeignKey("reconciliation_runs.id"), nullable=False, index=True
    )
    invoice_line_id = Column(
        String, ForeignKey("invoice_lines.id"), nullable=False, index=True
    )
    rule_code = Column(String, nullable=False)  # R001..R008
    severity = Column(String, nullable=False, default="medium")
    status = Column(String, nullable=False, default="open")
    message = Column(Text, nullable=False)
    quantified_amount = Column(Numeric(18, 6), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


# ---------------- Client-side public keys ----------------


class UserPublicKey(Base):
    __tablename__ = "user_public_keys"
    id = Column(String, primary_key=True, default=_uuid)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    spki_b64 = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    revoked_at = Column(DateTime(timezone=True), nullable=True)


# ---------------- Signing keys ----------------


class UserSigningKey(Base):
    __tablename__ = "user_signing_keys"
    id = Column(String, primary_key=True, default=_uuid)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    algorithm = Column(String, nullable=False, default="ECDSA-P256")
    public_key_pem = Column(Text, nullable=False)
    encrypted_private_key = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    revoked_at = Column(DateTime(timezone=True), nullable=True)


# ---------------- Cases / Approvals ----------------


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_cases_site_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, ForeignKey("sites.id"), nullable=True, index=True)
    finding_id = Column(String, ForeignKey("findings.id"), nullable=True, index=True)
    assignee_id = Column(String, nullable=True)
    status = Column(String, nullable=False, default="open")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class CaseComment(Base):
    __tablename__ = "case_comments"
    id = Column(String, primary_key=True, default=_uuid)
    case_id = Column(String, ForeignKey("cases.id"), nullable=False, index=True)
    author_id = Column(String, nullable=False)
    body = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Approval(Base):
    __tablename__ = "approvals"
    id = Column(String, primary_key=True, default=_uuid)
    run_id = Column(
        String, ForeignKey("reconciliation_runs.id"), nullable=False, index=True
    )
    invoice_line_id = Column(
        String, ForeignKey("invoice_lines.id"), nullable=False, index=True
    )
    approver_id = Column(String, nullable=False)
    decision = Column(String, nullable=False)  # approved/rejected/override
    amount = Column(Numeric(18, 6), nullable=False)
    reason = Column(Text, nullable=True)
    version = Column(Integer, nullable=False, default=1)
    attestation_hash = Column(String, nullable=True)
    signature = Column(Text, nullable=True)
    signer_key_id = Column(String, ForeignKey("user_signing_keys.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("run_id", "invoice_line_id", name="uq_approval_run_line"),
    )


# ---------------- Audit / Export ----------------


class Reversal(Base):
    """An append only correction of an approval. The original is never edited."""

    __tablename__ = "reversals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_reversals_site_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, ForeignKey("sites.id"), nullable=False, index=True)
    approval_id = Column(String, ForeignKey("approvals.id"), nullable=False, index=True)
    amount = Column(Numeric(18, 6), nullable=False)
    currency = Column(String, nullable=False, default="USD")
    reason = Column(Text, nullable=False)
    status = Column(String, nullable=False, default="requested")
    requested_by = Column(String, nullable=False)
    requested_at = Column(DateTime(timezone=True), server_default=func.now())
    decided_by = Column(String, nullable=True)
    decided_at = Column(DateTime(timezone=True), nullable=True)
    decision_reason = Column(Text, nullable=True)
    attestation_hash = Column(String, nullable=True)
    signature = Column(Text, nullable=True)
    signer_key_id = Column(String, ForeignKey("user_signing_keys.id"), nullable=True)


class Dispute(Base):
    """A contractor dispute recorded against an invoice line.

    It records a disagreement and its resolution. It never changes an approved
    amount by itself.
    """

    __tablename__ = "disputes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_disputes_site_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, ForeignKey("sites.id"), nullable=False, index=True)
    invoice_line_id = Column(
        String, ForeignKey("invoice_lines.id"), nullable=False, index=True
    )
    counterparty = Column(String, nullable=False)
    grounds = Column(Text, nullable=False)
    amount = Column(Numeric(18, 6), nullable=False)
    currency = Column(String, nullable=False, default="USD")
    status = Column(String, nullable=False, default="open")
    resolution = Column(Text, nullable=True)
    opened_by = Column(String, nullable=False)
    opened_at = Column(DateTime(timezone=True), server_default=func.now())
    due_at = Column(DateTime(timezone=True), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    revision = Column(Integer, nullable=False, default=1, server_default="1")


# ---------------- Audit / Export ----------------


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, nullable=True, index=True)
    site_id = Column(String, nullable=True, index=True)
    actor_id = Column(String, nullable=True)
    action = Column(String, nullable=False)
    entity_type = Column(String, nullable=False)
    entity_id = Column(String, nullable=False)
    old_value = Column(Text, nullable=True)
    new_value = Column(Text, nullable=True)
    request_id = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ExportBatch(Base):
    __tablename__ = "export_batches"
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, ForeignKey("sites.id"), nullable=True, index=True)
    status = Column(String, nullable=False, default="created")
    artifact_hash = Column(String, nullable=True)
    created_by = Column(String, nullable=True)
    run_id = Column(
        String, ForeignKey("reconciliation_runs.id"), nullable=True, unique=True
    )
    idempotency_key = Column(String, nullable=True)
    artifact_text = Column(Text, nullable=True)
    attestation_hash = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint(
            "org_id", "site_id", "idempotency_key", name="uq_export_idempotency"
        ),
        UniqueConstraint("id", "org_id", name="uq_export_batches_id_org"),
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_export_batches_site_org",
        ),
        ForeignKeyConstraint(
            ["run_id", "org_id"],
            ["reconciliation_runs.id", "reconciliation_runs.org_id"],
            name="fk_export_batches_run_org",
        ),
    )


class ExportLine(Base):
    __tablename__ = "export_lines"
    id = Column(String, primary_key=True, default=_uuid)
    export_batch_id = Column(
        String, ForeignKey("export_batches.id"), nullable=False, index=True
    )
    invoice_line_id = Column(
        String, ForeignKey("invoice_lines.id"), nullable=False, index=True
    )
    approval_id = Column(String, ForeignKey("approvals.id"), nullable=True)
    amount_minor = Column(Integer, nullable=False)
    currency = Column(String, nullable=False, default="USD")
    provenance = Column(Text, nullable=True)


class JobRun(Base):
    __tablename__ = "job_runs"
    id = Column(String, primary_key=True, default=_uuid)
    kind = Column(String, nullable=False)
    status = Column(String, nullable=False, default="queued")
    payload = Column(Text, nullable=True)
    result = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)
    idempotency_key = Column(String, nullable=True, index=True)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=True, index=True)
    site_id = Column(String, ForeignKey("sites.id"), nullable=True, index=True)
    created_by = Column(String, ForeignKey("users.id"), nullable=True)
    attempts = Column(Integer, nullable=False, default=0, server_default="0")
    available_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    lease_until = Column(DateTime(timezone=True), nullable=True)
    lease_token = Column(String, nullable=True)
    __table_args__ = (
        UniqueConstraint(
            "org_id", "site_id", "kind", "idempotency_key", name="uq_job_idempotency"
        ),
    )


# ---------------- Assurance memory (hypothesis and outcome ledger) ----------------


class AssuranceHypothesis(Base):
    """A stated, baselined belief about one assurance rule.

    Confidence is a human judgment stored with its rationale. Nothing in
    the system updates it automatically, matching ADR-004's rejection of a
    scalar confidence score.
    """

    __tablename__ = "assurance_hypotheses"
    __table_args__ = (
        UniqueConstraint("id", "org_id", name="uq_assurance_hypotheses_id_org"),
        UniqueConstraint(
            "org_id", "rule_code", "version", name="uq_assurance_hypothesis_version"
        ),
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_assurance_hypotheses_site_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=False, index=True)
    rule_code = Column(String, nullable=False, index=True)
    statement = Column(Text, nullable=False)
    baseline_json = Column(Text, nullable=False, default="{}")
    confidence = Column(Numeric(5, 4), nullable=True)
    confidence_rationale = Column(Text, nullable=True)
    version = Column(Integer, nullable=False, default=1)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    superseded_at = Column(DateTime(timezone=True), nullable=True)


class AssuranceOutcome(Base):
    """Append-only evidence for or against a hypothesis. Never updated."""

    __tablename__ = "assurance_outcomes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["hypothesis_id", "org_id"],
            ["assurance_hypotheses.id", "assurance_hypotheses.org_id"],
            name="fk_assurance_outcomes_hypothesis_org",
        ),
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_assurance_outcomes_site_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=False, index=True)
    hypothesis_id = Column(String, nullable=False, index=True)
    finding_id = Column(String, ForeignKey("findings.id"), nullable=True, index=True)
    source = Column(String, nullable=False)  # investigation / corpus / synthetic
    result = Column(String, nullable=False)  # supported / rejected / inconclusive
    metrics_json = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    recorded_by = Column(String, nullable=True)
    recorded_at = Column(DateTime(timezone=True), server_default=func.now())


# ---------------- Governance workflows and regulatory reference ----------------
# PRD v1 sections 5 and 6. Mining process names are spelled out in full in
# API payloads so they cannot be confused with ADR-006 Internet RFCs.


class ChangeRequest(Base):
    """A formal proposal to change an approved contract baseline.

    A draft or pending request changes nothing. Only the implemented
    transition, after a distinct approval, creates a new approved contract
    version and a linked variation.
    """

    __tablename__ = "change_requests"
    __table_args__ = (
        UniqueConstraint("id", "org_id", name="uq_change_requests_id_org"),
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_change_requests_site_org",
        ),
        ForeignKeyConstraint(
            ["contract_id", "org_id"],
            ["contracts.id", "contracts.org_id"],
            name="fk_change_requests_contract_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=False, index=True)
    contract_id = Column(String, nullable=False, index=True)
    title = Column(String, nullable=False)
    category = Column(String, nullable=False, default="scope")
    status = Column(String, nullable=False, default="draft", index=True)
    current_state = Column(Text, nullable=False)
    proposed_change = Column(Text, nullable=False)
    reason = Column(Text, nullable=False)
    urgency = Column(String, nullable=False, default="normal")
    requested_effective_at = Column(DateTime(timezone=True), nullable=True)
    cost_impact_amount = Column(Numeric(18, 6), nullable=True)
    cost_currency = Column(String, nullable=True)
    quantity_delta = Column(Numeric(18, 6), nullable=True)
    affected_work_code = Column(String, nullable=True)
    rate_delta = Column(Numeric(18, 6), nullable=True)
    schedule_impact = Column(Text, nullable=True)
    technical_impact = Column(Text, nullable=True)
    safety_impact = Column(Text, nullable=True)
    environment_impact = Column(Text, nullable=True)
    operational_impact = Column(Text, nullable=True)
    regulatory_impact = Column(Text, nullable=True)
    risk_assessment = Column(Text, nullable=True)
    alternatives = Column(Text, nullable=True)
    implementation_plan = Column(Text, nullable=True)
    rollback_plan = Column(Text, nullable=True)
    supporting_document_refs = Column(Text, nullable=True)
    requester_id = Column(String, nullable=False, index=True)
    assigned_reviewer_id = Column(String, nullable=True)
    decision_by = Column(String, nullable=True)
    decision_at = Column(DateTime(timezone=True), nullable=True)
    decision_notes = Column(Text, nullable=True)
    variation_id = Column(
        String, ForeignKey("contract_variations.id"), nullable=True, index=True
    )
    resulting_version_id = Column(
        String, ForeignKey("contract_versions.id"), nullable=True, index=True
    )
    revision = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ClarificationRequest(Base):
    """A formal question about a clause, record or reference.

    A clarification never amends a contract. If the answer changes an
    entitlement, a separate approved change request must carry it.
    """

    __tablename__ = "clarification_requests"
    __table_args__ = (
        UniqueConstraint("id", "org_id", name="uq_clarification_requests_id_org"),
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_clarification_requests_site_org",
        ),
        ForeignKeyConstraint(
            ["contract_id", "org_id"],
            ["contracts.id", "contracts.org_id"],
            name="fk_clarifications_contract_org",
        ),
        ForeignKeyConstraint(
            ["statutory_instrument_id", "org_id"],
            ["statutory_instruments.id", "statutory_instruments.org_id"],
            name="fk_clarifications_si_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=False, index=True)
    contract_id = Column(String, nullable=True, index=True)
    invoice_line_id = Column(
        String, ForeignKey("invoice_lines.id"), nullable=True, index=True
    )
    finding_id = Column(String, ForeignKey("findings.id"), nullable=True, index=True)
    work_record_id = Column(
        String, ForeignKey("work_records.id"), nullable=True, index=True
    )
    statutory_instrument_id = Column(String, nullable=True, index=True)
    linked_change_request_id = Column(
        String, ForeignKey("change_requests.id"), nullable=True, index=True
    )
    subject = Column(String, nullable=False)
    category = Column(String, nullable=False, default="contract_interpretation")
    question = Column(Text, nullable=False)
    context = Column(Text, nullable=True)
    clause_reference = Column(Text, nullable=True)
    status = Column(String, nullable=False, default="draft", index=True)
    priority = Column(String, nullable=False, default="normal")
    operational_impact = Column(Text, nullable=True)
    financial_impact_amount = Column(Numeric(18, 6), nullable=True)
    requester_id = Column(String, nullable=False, index=True)
    assigned_to_id = Column(String, nullable=True, index=True)
    responder_id = Column(String, nullable=True)
    responded_at = Column(DateTime(timezone=True), nullable=True)
    response = Column(Text, nullable=True)
    response_document_refs = Column(Text, nullable=True)
    resolution_summary = Column(Text, nullable=True)
    resolved_by = Column(String, nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    closed_at = Column(DateTime(timezone=True), nullable=True)
    due_at = Column(DateTime(timezone=True), nullable=True)
    revision = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class StatutoryInstrument(Base):
    """A regulatory reference record with source provenance.

    Source fields are set at registration and are not edited by the API.
    A later instrument or version is a new row linked through
    supersedes_id. Applicability is a human recorded assessment and is
    never a system legal conclusion.
    """

    __tablename__ = "statutory_instruments"
    __table_args__ = (
        UniqueConstraint("id", "org_id", name="uq_statutory_instruments_id_org"),
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_statutory_instruments_site_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=True, index=True)
    title = Column(String, nullable=False)
    si_number = Column(String, nullable=False, index=True)
    si_year = Column(Integer, nullable=False, index=True)
    issuing_authority = Column(String, nullable=False)
    enabling_act = Column(String, nullable=True)
    publication_date = Column(DateTime(timezone=True), nullable=True)
    effective_date = Column(DateTime(timezone=True), nullable=True)
    status = Column(String, nullable=False, default="unknown", index=True)
    verification_status = Column(
        String, nullable=False, default="user_uploaded_unverified", index=True
    )
    source_url = Column(String, nullable=True)
    source_file_ref = Column(String, nullable=True)
    retrieved_at = Column(DateTime(timezone=True), nullable=True)
    source_verified_by = Column(String, nullable=True)
    source_verified_at = Column(DateTime(timezone=True), nullable=True)
    language = Column(String, nullable=False, default="en")
    document_version = Column(String, nullable=False, default="1")
    tags = Column(Text, nullable=True)
    supersedes_id = Column(
        String, ForeignKey("statutory_instruments.id"), nullable=True, index=True
    )
    relationship_type = Column(String, nullable=True)
    applicability_status = Column(
        String, nullable=False, default="not_assessed", index=True
    )
    applicability_reviewer_id = Column(String, nullable=True)
    applicability_rationale = Column(Text, nullable=True)
    applicability_reviewed_at = Column(DateTime(timezone=True), nullable=True)
    registered_by = Column(String, nullable=False, index=True)
    revision = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class RegulatoryObligation(Base):
    """A human maintained obligation mapped to one SI provision.

    Evidence status records whether supporting material has been attached
    and reviewed. There is deliberately no compliant status a user can set.
    """

    __tablename__ = "regulatory_obligations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["statutory_instrument_id", "org_id"],
            ["statutory_instruments.id", "statutory_instruments.org_id"],
            name="fk_obligations_si_org",
        ),
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_obligations_site_org",
        ),
        ForeignKeyConstraint(
            ["contractor_id", "org_id"],
            ["contractors.id", "contractors.org_id"],
            name="fk_obligations_contractor_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=True, index=True)
    statutory_instrument_id = Column(String, nullable=False, index=True)
    provision_ref = Column(String, nullable=False)
    summary = Column(Text, nullable=False)
    responsible_owner_id = Column(String, nullable=True, index=True)
    control_owner_id = Column(String, nullable=True, index=True)
    activity = Column(String, nullable=True)
    contractor_id = Column(String, nullable=True, index=True)
    asset_ref = Column(String, nullable=True)
    required_evidence = Column(Text, nullable=True)
    review_frequency_days = Column(Integer, nullable=True)
    due_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(String, nullable=False, default="open", index=True)
    evidence_status = Column(String, nullable=False, default="not_started", index=True)
    evidence_refs = Column(Text, nullable=True)
    impact_review_required = Column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    last_reviewed_at = Column(DateTime(timezone=True), nullable=True)
    revision = Column(Integer, nullable=False, default=1, server_default="1")
    created_by = Column(String, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ImpactReviewTask(Base):
    """A human review task generated when a statutory instrument changes."""

    __tablename__ = "impact_review_tasks"
    __table_args__ = (
        UniqueConstraint("id", "org_id", name="uq_impact_review_tasks_id_org"),
        UniqueConstraint("org_id", "dedupe_key", name="uq_impact_tasks_dedupe"),
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_impact_tasks_site_org",
        ),
        ForeignKeyConstraint(
            ["statutory_instrument_id", "org_id"],
            ["statutory_instruments.id", "statutory_instruments.org_id"],
            name="fk_impact_tasks_si_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=True, index=True)
    statutory_instrument_id = Column(String, nullable=False, index=True)
    superseded_instrument_id = Column(String, nullable=True, index=True)
    obligation_id = Column(
        String, ForeignKey("regulatory_obligations.id"), nullable=True, index=True
    )
    contract_id = Column(String, nullable=True, index=True)
    finding_id = Column(String, ForeignKey("findings.id"), nullable=True, index=True)
    subject_type = Column(String, nullable=False, index=True)
    subject_id = Column(String, nullable=False, index=True)
    title = Column(String, nullable=False)
    status = Column(String, nullable=False, default="open", index=True)
    assignee_user_id = Column(String, nullable=True, index=True)
    due_at = Column(DateTime(timezone=True), nullable=True)
    resolution_notes = Column(Text, nullable=True)
    completed_by = Column(String, nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    dedupe_key = Column(String, nullable=False)
    revision = Column(Integer, nullable=False, default=1, server_default="1")
    created_by = Column(String, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class GovernanceAttachment(Base):
    """A quarantined file linked to one governance entity.

    The linked EvidenceFile row carries object storage key, hash and scan
    verdict. Attachment rows are append only in the API.
    """

    __tablename__ = "governance_attachments"
    __table_args__ = (
        UniqueConstraint("id", "org_id", name="uq_governance_attachments_id_org"),
        ForeignKeyConstraint(
            ["evidence_file_id", "org_id"],
            ["evidence_files.id", "evidence_files.org_id"],
            name="fk_governance_attachments_file_org",
        ),
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_governance_attachments_site_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=False, index=True)
    entity_type = Column(String, nullable=False, index=True)
    entity_id = Column(String, nullable=False, index=True)
    evidence_file_id = Column(String, nullable=False, index=True)
    category = Column(String, nullable=False, default="supporting")
    uploaded_by = Column(String, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Notification(Base):
    """An in app notification for one recipient user."""

    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("org_id", "dedupe_key", name="uq_notifications_dedupe"),
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_notifications_site_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=True, index=True)
    recipient_user_id = Column(String, nullable=False, index=True)
    kind = Column(String, nullable=False, index=True)
    title = Column(String, nullable=False)
    body = Column(Text, nullable=True)
    entity_type = Column(String, nullable=True, index=True)
    entity_id = Column(String, nullable=True, index=True)
    link_path = Column(String, nullable=True)
    dedupe_key = Column(String, nullable=False)
    read_at = Column(DateTime(timezone=True), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ApprovalPolicy(Base):
    """Configurable senior approval threshold for change requests."""

    __tablename__ = "approval_policies"
    __table_args__ = (
        UniqueConstraint("org_id", "site_id", name="uq_approval_policy_site"),
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_approval_policies_site_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=False, index=True)
    change_threshold_amount = Column(Numeric(18, 6), nullable=True)
    threshold_currency = Column(String, nullable=True)
    senior_approval_required_above_threshold = Column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    revision = Column(Integer, nullable=False, default=1, server_default="1")
    updated_by = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


# ---------------- Enterprise Assurance (0019) ----------------


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"
    __table_args__ = (
        UniqueConstraint(
            "org_id",
            "actor_id",
            "method",
            "path",
            "idempotency_key",
            name="uq_idempotency_scope",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=True)
    actor_id = Column(String, nullable=False)
    method = Column(String, nullable=False)
    path = Column(String, nullable=False)
    idempotency_key = Column(String, nullable=False)
    request_hash = Column(String, nullable=False)
    status_code = Column(Integer, nullable=False, default=200, server_default="200")
    response_json = Column(Text, nullable=False)
    entity_type = Column(String, nullable=True)
    entity_id = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=True)
    event_type = Column(String, nullable=False)
    entity_type = Column(String, nullable=False)
    entity_id = Column(String, nullable=False)
    payload_json = Column(Text, nullable=False, default="{}", server_default="{}")
    status = Column(
        String, nullable=False, default="pending", server_default="pending", index=True
    )
    attempts = Column(Integer, nullable=False, default=0, server_default="0")
    available_at = Column(DateTime(timezone=True), server_default=func.now())
    processed_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class WorkTypeConfig(Base):
    __tablename__ = "work_type_configs"
    __table_args__ = (
        UniqueConstraint("org_id", "site_id", "work_code", name="uq_work_type_code"),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=True)
    work_code = Column(String, nullable=False)
    description = Column(String, nullable=False)
    default_unit = Column(String, nullable=True)
    category = Column(String, nullable=True)
    created_by = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (
        UniqueConstraint("id", "org_id", name="uq_projects_id_org"),
        UniqueConstraint("org_id", "code", name="uq_projects_org_code"),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=True)
    code = Column(String, nullable=False)
    name = Column(String, nullable=False)
    external_id = Column(String, nullable=True)
    source_system = Column(String, nullable=True)
    budget_amount = Column(Numeric(18, 2), nullable=True)
    currency = Column(String, nullable=False, default="USD", server_default="USD")
    status = Column(String, nullable=False, default="active", server_default="active")
    created_by = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ExplorationProgramme(Base):
    __tablename__ = "exploration_programmes"
    __table_args__ = (
        UniqueConstraint("id", "org_id", name="uq_exploration_programmes_id_org"),
        UniqueConstraint("org_id", "site_id", "code", name="uq_programmes_site_code"),
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_programmes_site_org",
        ),
        ForeignKeyConstraint(
            ["project_id", "org_id"],
            ["projects.id", "projects.org_id"],
            name="fk_programmes_project_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=False, index=True)
    project_id = Column(String, nullable=True)
    code = Column(String, nullable=False)
    name = Column(String, nullable=False)
    tenement = Column(String, nullable=True)
    external_id = Column(String, nullable=True)
    source_system = Column(String, nullable=True)
    budget_amount = Column(Numeric(18, 2), nullable=True)
    currency = Column(String, nullable=False, default="USD", server_default="USD")
    status = Column(String, nullable=False, default="active", server_default="active")
    start_date = Column(DateTime(timezone=True), nullable=True)
    end_date = Column(DateTime(timezone=True), nullable=True)
    created_by = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class GeologicalTarget(Base):
    __tablename__ = "geological_targets"
    __table_args__ = (
        UniqueConstraint("id", "org_id", name="uq_geological_targets_id_org"),
        UniqueConstraint("programme_id", "code", name="uq_targets_programme_code"),
        ForeignKeyConstraint(
            ["programme_id", "org_id"],
            ["exploration_programmes.id", "exploration_programmes.org_id"],
            name="fk_targets_programme_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=False)
    programme_id = Column(String, nullable=False)
    code = Column(String, nullable=False)
    name = Column(String, nullable=False)
    external_id = Column(String, nullable=True)
    created_by = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Drillhole(Base):
    __tablename__ = "drillholes"
    __table_args__ = (
        UniqueConstraint("id", "org_id", name="uq_drillholes_id_org"),
        UniqueConstraint(
            "org_id", "site_id", "hole_id", name="uq_drillholes_site_hole"
        ),
        ForeignKeyConstraint(
            ["programme_id", "org_id"],
            ["exploration_programmes.id", "exploration_programmes.org_id"],
            name="fk_drillholes_programme_org",
        ),
        ForeignKeyConstraint(
            ["target_id", "org_id"],
            ["geological_targets.id", "geological_targets.org_id"],
            name="fk_drillholes_target_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=False)
    programme_id = Column(String, nullable=False, index=True)
    target_id = Column(String, nullable=True)
    hole_id = Column(String, nullable=False)
    external_id = Column(String, nullable=True)
    source_system = Column(String, nullable=True)
    planned_depth_m = Column(Numeric(18, 4), nullable=True)
    recorded_max_depth_m = Column(Numeric(18, 4), nullable=True)
    actual_drilled_m = Column(Numeric(18, 4), nullable=True)
    redrilled_m = Column(Numeric(18, 4), nullable=True)
    billable_m = Column(Numeric(18, 4), nullable=True)
    accepted_m = Column(Numeric(18, 4), nullable=True)
    status = Column(String, nullable=False, default="planned", server_default="planned")
    notes = Column(Text, nullable=True)
    created_by = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ValueOutcome(Base):
    __tablename__ = "value_outcomes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_value_outcomes_site_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=False)
    category = Column(String, nullable=False, index=True)
    amount = Column(Numeric(18, 2), nullable=False)
    currency = Column(String, nullable=False, default="USD", server_default="USD")
    invoice_line_id = Column(String, nullable=True)
    run_id = Column(String, nullable=True)
    dispute_id = Column(String, nullable=True)
    reversal_id = Column(String, nullable=True)
    reference_code = Column(String, nullable=True)
    evidence_notes = Column(Text, nullable=False)
    review_time_minutes = Column(Integer, nullable=True)
    baseline_minutes = Column(Integer, nullable=True)
    status = Column(
        String, nullable=False, default="recorded", server_default="recorded"
    )
    recorded_by = Column(String, nullable=False)
    confirmed_by = Column(String, nullable=True)
    confirmed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ICReport(Base):
    __tablename__ = "ic_reports"
    __table_args__ = (
        ForeignKeyConstraint(
            ["site_id", "org_id"],
            ["sites.id", "sites.org_id"],
            name="fk_ic_reports_site_org",
        ),
    )
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=False)
    project_id = Column(String, nullable=True)
    title = Column(String, nullable=False)
    period_start = Column(DateTime(timezone=True), nullable=True)
    period_end = Column(DateTime(timezone=True), nullable=True)
    currency = Column(String, nullable=False, default="USD", server_default="USD")
    prior_report_id = Column(String, nullable=True)
    status = Column(String, nullable=False, default="frozen", server_default="frozen")
    snapshot_json = Column(Text, nullable=False)
    content_hash = Column(String, nullable=False)
    created_by = Column(String, nullable=False)
    frozen_at = Column(DateTime(timezone=True), server_default=func.now())
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class TenantEntitlement(Base):
    __tablename__ = "tenant_entitlements"
    __table_args__ = (UniqueConstraint("org_id", name="uq_tenant_entitlements_org"),)
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    max_projects = Column(Integer, nullable=True)
    max_users = Column(Integer, nullable=True)
    max_monthly_transactions = Column(Integer, nullable=True)
    enabled_modules_json = Column(
        Text, nullable=False, default='["core"]', server_default='["core"]'
    )
    support_tier = Column(
        String, nullable=False, default="pilot", server_default="pilot"
    )
    valid_from = Column(DateTime(timezone=True), nullable=True)
    valid_until = Column(DateTime(timezone=True), nullable=True)
    evaluation_only = Column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    read_only_on_expiry = Column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    deployment_rights = Column(
        String, nullable=False, default="hosted_demo", server_default="hosted_demo"
    )
    notes = Column(Text, nullable=True)
    updated_by = Column(String, nullable=True)
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class WebhookSubscription(Base):
    __tablename__ = "webhook_subscriptions"
    id = Column(String, primary_key=True, default=_uuid)
    org_id = Column(String, ForeignKey("organisations.id"), nullable=False, index=True)
    site_id = Column(String, nullable=True)
    name = Column(String, nullable=False)
    target_url = Column(String, nullable=False)
    event_types_json = Column(Text, nullable=False, default="[]", server_default="[]")
    signing_secret_encrypted = Column(Text, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True, server_default="true")
    created_by = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
