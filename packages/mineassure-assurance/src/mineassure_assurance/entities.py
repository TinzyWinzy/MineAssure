"""Typed entities of the assurance ontology.

Every entity is an immutable node with a stable string identity. Facts that
change over time carry a valid interval and a recorded timestamp, which keeps
business time separate from the time we learned about it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import Protocol

from mineassure_assurance.primitives import (
    DateInterval,
    Money,
    Quantity,
    Rate,
)


class Node(Protocol):
    """Anything the assurance graph can hold."""

    id: str


class Role(StrEnum):
    ADMIN = "admin"
    CONTRACT_PREPARER = "contract_preparer"
    CONTRACT_APPROVER = "contract_approver"
    OPERATIONS_VERIFIER = "operations_verifier"
    AP_ANALYST = "ap_analyst"
    FINANCE_APPROVER = "finance_approver"
    AUDITOR = "auditor"
    PARTNER = "partner"


class ContractStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    EXPIRED = "expired"


class ContractVersionStatus(StrEnum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    SUPERSEDED = "superseded"
    EXPIRED = "expired"


class PricingModel(StrEnum):
    HOURLY = "hourly"
    PER_TONNE = "per_tonne"
    PER_METRE = "per_metre"
    STANDBY = "standby"
    MINIMUM = "minimum"
    FUEL_PASS_THROUGH = "fuel_pass_through"


class EvidenceKind(StrEnum):
    SHIFT_LOG = "shift_log"
    TELEMETRY = "telemetry"
    WEIGHBRIDGE = "weighbridge"
    DISPATCH = "dispatch"
    MANUAL = "manual"
    ERP = "erp"
    CONTRACTOR_PORTAL = "contractor_portal"


class TrustLevel(StrEnum):
    PRIMARY = "primary"
    CORROBORATED = "corroborated"
    UNVERIFIED = "unverified"
    CONFLICTING = "conflicting"


class WorkRecordStatus(StrEnum):
    UNATTESTED = "unattested"
    ATTESTED = "attested"
    CONFLICTED = "conflicted"
    REJECTED = "rejected"


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SUPERSEDED = "superseded"


class Outcome(StrEnum):
    SUPPORTED = "supported"
    PARTIALLY_SUPPORTED = "partially_supported"
    UNVERIFIED = "unverified"
    EXCEEDED = "exceeded"
    DUPLICATE = "duplicate"
    OUT_OF_PERIOD = "out_of_period"


class Severity(StrEnum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    BLOCKING = "blocking"


class ValidationStatus(StrEnum):
    CANDIDATE = "candidate"
    REQUIRES_EVIDENCE = "requires_evidence"
    VALIDATED = "validated"
    CONFIRMED = "confirmed"
    LIKELY_FALSE_POSITIVE = "likely_false_positive"


class DisputeState(StrEnum):
    OPEN = "open"
    EVIDENCE_REQUESTED = "evidence_requested"
    UNDER_REVIEW = "under_review"
    RESOLVED = "resolved"
    ESCALATED = "escalated"


class ReversalStatus(StrEnum):
    REQUESTED = "requested"
    APPROVED = "approved"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class Organisation:
    id: str
    name: str


@dataclass(frozen=True, slots=True)
class Site:
    id: str
    organisation_id: str
    name: str
    timezone: str = "UTC"


@dataclass(frozen=True, slots=True)
class User:
    id: str
    name: str
    public_key: str | None = None


@dataclass(frozen=True, slots=True)
class Membership:
    id: str
    user_id: str
    organisation_id: str
    site_id: str | None
    role: Role
    valid: DateInterval


@dataclass(frozen=True, slots=True)
class Contractor:
    id: str
    legal_name: str
    supplier_identity: str


@dataclass(frozen=True, slots=True)
class Contract:
    id: str
    site_id: str
    contractor_id: str
    currency: str
    pricing_model: PricingModel
    status: ContractStatus


@dataclass(frozen=True, slots=True)
class ContractVersion:
    id: str
    contract_id: str
    version_no: int
    effective: DateInterval
    status: ContractVersionStatus
    content_hash: str
    recorded_at: datetime
    approved_by: str | None = None
    superseded_by: str | None = None


@dataclass(frozen=True, slots=True)
class RateLine:
    id: str
    contract_version_id: str
    work_code: str
    unit: str
    rate: Rate
    effective: DateInterval
    cap_quantity: Quantity | None = None


@dataclass(frozen=True, slots=True)
class ContractVariation:
    id: str
    contract_id: str
    contract_version_id: str
    scope: str
    effective: DateInterval
    approved_by: str | None
    recorded_at: datetime


@dataclass(frozen=True, slots=True)
class EvidenceSource:
    id: str
    kind: EvidenceKind
    trust: TrustLevel
    system: str


@dataclass(frozen=True, slots=True)
class EvidenceFile:
    id: str
    source_id: str
    checksum: str
    mime_type: str
    uploaded_by: str
    recorded_at: datetime


@dataclass(frozen=True, slots=True)
class WorkRecord:
    id: str
    evidence_file_id: str
    site_id: str
    contractor_id: str
    work_code: str
    quantity: Quantity
    service_date: date
    shift: str
    attested_by: str | None
    attested_at: datetime | None
    status: WorkRecordStatus


@dataclass(frozen=True, slots=True)
class EvidenceAllocation:
    id: str
    work_record_id: str
    invoice_line_id: str
    quantity: Quantity
    recorded_at: datetime


@dataclass(frozen=True, slots=True)
class Invoice:
    id: str
    contractor_id: str
    site_id: str
    supplier_invoice_no: str
    period: DateInterval
    currency: str
    total: Money
    fingerprint: str
    prepared_by: str
    recorded_at: datetime


@dataclass(frozen=True, slots=True)
class InvoiceLine:
    id: str
    invoice_id: str
    work_code: str
    quantity: Quantity
    rate: Rate
    amount: Money
    service_period: DateInterval


@dataclass(frozen=True, slots=True)
class ReconciliationRun:
    id: str
    input_snapshot_hash: str
    rule_set_version: str
    created_at: datetime
    status: RunStatus
    supersedes_id: str | None = None
    created_by: str | None = None


@dataclass(frozen=True, slots=True)
class LineResult:
    id: str
    run_id: str
    invoice_line_id: str
    invoiced: Money
    supported: Money
    unverified: Money
    variance: Money | None
    outcome: Outcome
    contract_version_id: str | None = None
    rate_line_id: str | None = None
    eligible_quantity: Quantity | None = None


@dataclass(frozen=True, slots=True)
class Finding:
    id: str
    line_result_id: str
    rule_code: str
    severity: Severity
    classification: str
    amount: Money | None = None
    remediation: str | None = None


@dataclass(frozen=True, slots=True)
class FindingValidation:
    """An append only step on the validation ladder of one finding.

    A rule hit starts as a candidate. Validation records the differential
    proof, the independent validator and the decision. Supersession keeps the
    history instead of editing it.
    """

    id: str
    finding_id: str
    status: ValidationStatus
    validator_id: str
    decided_at: datetime
    rationale: str
    baseline_amount: Money | None = None
    contested_amount: Money | None = None
    differential_amount: Money | None = None
    signature: str | None = None
    superseded_by: str | None = None


@dataclass(frozen=True, slots=True)
class Delegation:
    id: str
    user_id: str
    site_id: str
    role: Role
    limit: Money
    valid: DateInterval
    granted_by: str


@dataclass(frozen=True, slots=True)
class Approval:
    id: str
    line_result_id: str
    run_id: str
    actor_id: str
    delegation_id: str
    amount: Money
    decided_at: datetime
    reason: str
    signature: str
    superseded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ExportBatch:
    id: str
    created_by: str
    created_at: datetime
    period: DateInterval
    content_hash: str
    signature: str


@dataclass(frozen=True, slots=True)
class ExportLine:
    id: str
    export_batch_id: str
    invoice_line_id: str
    approval_id: str
    amount: Money


@dataclass(frozen=True, slots=True)
class AuditEvent:
    id: str
    actor_id: str
    action: str
    subject_type: str
    subject_id: str
    at: datetime
    before_hash: str | None
    after_hash: str
    reason: str


@dataclass(frozen=True, slots=True)
class Dispute:
    id: str
    invoice_line_id: str
    raised_by: str
    grounds: str
    amount: Money
    state: DisputeState
    opened_at: datetime


@dataclass(frozen=True, slots=True)
class Reversal:
    """An append only correction of an approval, never an edit."""

    id: str
    approval_id: str
    amount: Money
    reason: str
    status: ReversalStatus
    requested_by: str
    requested_at: datetime
    decided_by: str | None
    decided_at: datetime | None
    signature: str | None
