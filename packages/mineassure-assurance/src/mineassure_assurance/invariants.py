"""Executable invariants of the assurance model.

Each invariant is a pure function over a frozen graph. A violation is a fact
with a subject, a severity and, where money is involved, an amount. The set is
the contract that any implementation of the assurance method must satisfy.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields
from datetime import datetime
from typing import Protocol

from mineassure_assurance.entities import (
    Approval,
    AuditEvent,
    Contract,
    ContractVersion,
    ContractVersionStatus,
    Delegation,
    EvidenceAllocation,
    ExportBatch,
    ExportLine,
    Finding,
    FindingValidation,
    Invoice,
    InvoiceLine,
    LineResult,
    Outcome,
    RateLine,
    ReconciliationRun,
    Reversal,
    ReversalStatus,
    Role,
    RunStatus,
    Severity,
    ValidationStatus,
    WorkRecord,
    WorkRecordStatus,
)
from mineassure_assurance.graph import AssuranceGraph
from mineassure_assurance.primitives import Money


@dataclass(frozen=True, slots=True)
class Violation:
    """A single, reproducible breach of one invariant."""

    invariant: str
    title: str
    severity: Severity
    subject_ids: tuple[str, ...]
    message: str
    amount: Money | None = None

    def sort_key(self) -> tuple[str, tuple[str, ...], str]:
        return (self.invariant, self.subject_ids, self.message)


@dataclass(frozen=True, slots=True)
class Index:
    """Precomputed lookups shared by every invariant in one verification."""

    as_of: datetime | None
    invoice_lines_by_invoice: Mapping[str, tuple[InvoiceLine, ...]]
    allocations_by_work_record: Mapping[str, tuple[EvidenceAllocation, ...]]
    allocations_by_invoice_line: Mapping[str, tuple[EvidenceAllocation, ...]]
    line_results_by_invoice_line: Mapping[str, tuple[LineResult, ...]]
    runs_by_id: Mapping[str, ReconciliationRun]
    latest_run_by_line: Mapping[str, ReconciliationRun]
    approvals_by_line_result: Mapping[str, tuple[Approval, ...]]
    reversals_by_approval: Mapping[str, tuple[Reversal, ...]]
    validations_by_finding: Mapping[str, tuple[FindingValidation, ...]]
    export_lines_by_approval: Mapping[str, tuple[ExportLine, ...]]
    audit_by_subject: Mapping[tuple[str, str], tuple[AuditEvent, ...]]
    contracts_by_site_contractor: Mapping[tuple[str, str], tuple[Contract, ...]]
    versions_by_contract: Mapping[str, tuple[ContractVersion, ...]]
    rate_lines_by_version: Mapping[str, tuple[RateLine, ...]]


def _group(items: Iterable[object], key) -> dict[object, tuple[object, ...]]:
    grouped: dict[object, list[object]] = defaultdict(list)
    for item in items:
        grouped[key(item)].append(item)
    return {name: tuple(values) for name, values in grouped.items()}


def build_index(graph: AssuranceGraph, as_of: datetime | None = None) -> Index:
    line_results = graph.all(LineResult)
    runs_by_id = {run.id: run for run in graph.all(ReconciliationRun)}
    latest: dict[str, ReconciliationRun] = {}
    for result in line_results:
        run = runs_by_id.get(result.run_id)
        if run is None or run.status != RunStatus.COMPLETED:
            continue
        current = latest.get(result.invoice_line_id)
        if current is None or (run.created_at, run.id) > (
            current.created_at,
            current.id,
        ):
            latest[result.invoice_line_id] = run
    return Index(
        as_of=as_of,
        invoice_lines_by_invoice=_group(
            graph.all(InvoiceLine), lambda line: line.invoice_id
        ),
        allocations_by_work_record=_group(
            graph.all(EvidenceAllocation), lambda item: item.work_record_id
        ),
        allocations_by_invoice_line=_group(
            graph.all(EvidenceAllocation), lambda item: item.invoice_line_id
        ),
        line_results_by_invoice_line=_group(
            line_results, lambda result: result.invoice_line_id
        ),
        runs_by_id=runs_by_id,
        latest_run_by_line=latest,
        approvals_by_line_result=_group(
            graph.all(Approval), lambda approval: approval.line_result_id
        ),
        reversals_by_approval=_group(
            graph.all(Reversal), lambda reversal: reversal.approval_id
        ),
        validations_by_finding=_group(
            graph.all(FindingValidation), lambda validation: validation.finding_id
        ),
        export_lines_by_approval=_group(
            graph.all(ExportLine), lambda line: line.approval_id
        ),
        audit_by_subject=_group(
            graph.all(AuditEvent),
            lambda event: (event.subject_type, event.subject_id),
        ),
        contracts_by_site_contractor=_group(
            graph.all(Contract),
            lambda contract: (contract.site_id, contract.contractor_id),
        ),
        versions_by_contract=_group(
            graph.all(ContractVersion), lambda version: version.contract_id
        ),
        rate_lines_by_version=_group(
            graph.all(RateLine), lambda rate: rate.contract_version_id
        ),
    )


class Invariant(Protocol):
    code: str
    title: str
    severity: Severity

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]: ...


class BaseInvariant:
    code: str
    title: str
    severity: Severity = Severity.BLOCKING

    def violation(
        self,
        message: str,
        *subject_ids: str,
        amount: Money | None = None,
        severity: Severity | None = None,
    ) -> Violation:
        return Violation(
            invariant=self.code,
            title=self.title,
            severity=severity or self.severity,
            subject_ids=tuple(subject_ids),
            message=message,
            amount=amount,
        )


class RateUniqueness(BaseInvariant):
    code = "I1"
    title = "Exactly one approved rate applies to each invoice line"

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]:
        for line in graph.all(InvoiceLine):
            invoice = graph.get(Invoice, line.invoice_id)
            if invoice is None:
                yield self.violation(
                    "invoice line references a missing invoice", line.id
                )
                continue
            contracts = index.contracts_by_site_contractor.get(
                (invoice.site_id, invoice.contractor_id), ()
            )
            if not contracts:
                yield self.violation(
                    "no contract matches the invoice site and contractor",
                    line.id,
                    invoice.id,
                )
                continue
            versions = tuple(
                version
                for contract in contracts
                for version in index.versions_by_contract.get(contract.id, ())
                if version.status == ContractVersionStatus.APPROVED
                and version.effective.covers(line.service_period)
            )
            if len(versions) != 1:
                yield self.violation(
                    "expected one approved contract version covering the service "
                    f"period, found {len(versions)}",
                    line.id,
                    *[version.id for version in versions],
                )
                continue
            version = versions[0]
            rates = tuple(
                rate
                for rate in index.rate_lines_by_version.get(version.id, ())
                if rate.work_code == line.work_code
                and rate.unit == line.quantity.unit
                and rate.effective.covers(line.service_period)
            )
            if len(rates) != 1:
                yield self.violation(
                    "expected one rate line for work code "
                    f"{line.work_code} and unit {line.quantity.unit}, "
                    f"found {len(rates)}",
                    line.id,
                    version.id,
                    *[rate.id for rate in rates],
                )


class EvidenceConservation(BaseInvariant):
    code = "I2"
    title = "Allocated evidence never exceeds attested work"

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]:
        for record in graph.all(WorkRecord):
            allocations = index.allocations_by_work_record.get(record.id, ())
            if not allocations:
                continue
            if record.status != WorkRecordStatus.ATTESTED:
                yield self.violation(
                    "work record has allocations but is not attested",
                    record.id,
                )
            allocated = 0
            total = record.quantity.value
            for allocation in allocations:
                if allocation.quantity.unit != record.quantity.unit:
                    yield self.violation(
                        "allocation unit does not match the work record unit",
                        allocation.id,
                        record.id,
                    )
                    continue
                allocated += allocation.quantity.value
            if allocated > total:
                yield self.violation(
                    f"allocated {allocated} exceeds attested {total}",
                    record.id,
                )


class NoDoubleClaim(BaseInvariant):
    code = "I3"
    title = "One work record does not support the same line twice"

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]:
        seen: set[tuple[str, str]] = set()
        for allocation in graph.all(EvidenceAllocation):
            if allocation.quantity.value == 0:
                yield self.violation("allocation has zero quantity", allocation.id)
            pair = (allocation.work_record_id, allocation.invoice_line_id)
            if pair in seen:
                yield self.violation(
                    "the same work record is allocated twice to one invoice line",
                    allocation.id,
                    allocation.work_record_id,
                    allocation.invoice_line_id,
                )
            seen.add(pair)
            record = graph.get(WorkRecord, allocation.work_record_id)
            line = graph.get(InvoiceLine, allocation.invoice_line_id)
            if record is None:
                yield self.violation(
                    "allocation references a missing work record", allocation.id
                )
                continue
            if line is None:
                yield self.violation(
                    "allocation references a missing invoice line", allocation.id
                )
                continue
            if record.work_code != line.work_code:
                yield self.violation(
                    "allocation joins a work record and an invoice line with "
                    "different work codes",
                    allocation.id,
                    record.id,
                    line.id,
                )
            if allocation.quantity.unit != line.quantity.unit:
                yield self.violation(
                    "allocation unit does not match the invoice line unit",
                    allocation.id,
                    line.id,
                )


class SupportBound(BaseInvariant):
    code = "I4"
    title = "Supported amounts stay inside the claim and its evidence"

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]:
        for result in graph.all(LineResult):
            line = graph.get(InvoiceLine, result.invoice_line_id)
            if line is None:
                yield self.violation(
                    "line result references a missing invoice line", result.id
                )
                continue
            run = index.runs_by_id.get(result.run_id)
            if run is None or run.status != RunStatus.COMPLETED:
                yield self.violation(
                    "line result does not reference a completed run", result.id
                )
            if result.supported > result.invoiced:
                yield self.violation(
                    "supported amount exceeds the invoiced amount",
                    result.id,
                    amount=result.supported,
                )
            if result.supported + result.unverified > result.invoiced:
                yield self.violation(
                    "supported plus unverified exceeds the invoiced amount",
                    result.id,
                    amount=result.supported + result.unverified,
                )
            if result.variance is not None:
                expected = result.invoiced - result.supported
                if result.variance.amount != expected.amount:
                    yield self.violation(
                        "variance is not the single invoiced minus supported "
                        "comparator",
                        result.id,
                        amount=result.variance,
                    )
            if result.outcome == Outcome.SUPPORTED and not result.unverified.is_zero:
                yield self.violation(
                    "a supported outcome carries an unverified amount", result.id
                )
            if result.rate_line_id and result.eligible_quantity:
                rate_line = graph.get(RateLine, result.rate_line_id)
                if rate_line is None:
                    yield self.violation(
                        "line result references a missing rate line", result.id
                    )
                elif rate_line.unit != result.eligible_quantity.unit:
                    yield self.violation(
                        "eligible quantity unit does not match the rate unit",
                        result.id,
                    )
                else:
                    ceiling = rate_line.rate.apply(result.eligible_quantity)
                    if result.supported > ceiling:
                        yield self.violation(
                            "supported amount exceeds eligible quantity at the "
                            "approved rate",
                            result.id,
                            amount=result.supported,
                        )


class ApprovalBound(BaseInvariant):
    code = "I5"
    title = "Approval stays within support, delegation and authority"

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]:
        for approval in graph.all(Approval):
            result = graph.get(LineResult, approval.line_result_id)
            if result is None:
                yield self.violation(
                    "approval references a missing line result", approval.id
                )
                continue
            if approval.amount > result.supported:
                yield self.violation(
                    "approved amount exceeds the supported amount",
                    approval.id,
                    result.id,
                    amount=approval.amount,
                )
            if approval.run_id != result.run_id:
                yield self.violation(
                    "approval does not reference the run that produced the result",
                    approval.id,
                    result.id,
                )
            delegation = graph.get(Delegation, approval.delegation_id)
            if delegation is None:
                yield self.violation(
                    "approval references a missing delegation", approval.id
                )
                continue
            if delegation.user_id != approval.actor_id:
                yield self.violation(
                    "delegation belongs to a different user", approval.id, delegation.id
                )
            if delegation.role != Role.FINANCE_APPROVER:
                yield self.violation(
                    "approval relies on a delegation that is not finance approval",
                    approval.id,
                    delegation.id,
                )
            if not delegation.valid.contains(approval.decided_at.date()):
                yield self.violation(
                    "delegation was not valid on the decision date",
                    approval.id,
                    delegation.id,
                )
            if approval.amount > delegation.limit:
                yield self.violation(
                    "approved amount exceeds the delegation limit",
                    approval.id,
                    delegation.id,
                    amount=approval.amount,
                )
            line = graph.get(InvoiceLine, result.invoice_line_id)
            invoice = graph.get(Invoice, line.invoice_id) if line else None
            if invoice is not None and delegation.site_id != invoice.site_id:
                yield self.violation(
                    "delegation is scoped to a different site",
                    approval.id,
                    delegation.id,
                )
        for result_id, approvals in index.approvals_by_line_result.items():
            active = tuple(
                approval for approval in approvals if approval.superseded_by is None
            )
            if len(active) > 1:
                yield self.violation(
                    "more than one active approval exists for a line result",
                    result_id,
                    *[approval.id for approval in active],
                )


class SeparationOfDuties(BaseInvariant):
    code = "I6"
    title = (
        "The approver is independent of preparation, attestation and contract approval"
    )

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]:
        for approval in graph.all(Approval):
            result = graph.get(LineResult, approval.line_result_id)
            if result is None:
                continue
            line = graph.get(InvoiceLine, result.invoice_line_id)
            if line is None:
                continue
            invoice = graph.get(Invoice, line.invoice_id)
            if invoice is not None and approval.actor_id == invoice.prepared_by:
                yield self.violation(
                    "approver prepared the invoice", approval.id, invoice.id
                )
            for allocation in index.allocations_by_invoice_line.get(line.id, ()):
                record = graph.get(WorkRecord, allocation.work_record_id)
                if (
                    record is not None
                    and record.attested_by is not None
                    and record.attested_by == approval.actor_id
                ):
                    yield self.violation(
                        "approver attested the underlying work",
                        approval.id,
                        record.id,
                    )
            if result.contract_version_id:
                version = graph.get(ContractVersion, result.contract_version_id)
                if (
                    version is not None
                    and version.approved_by is not None
                    and version.approved_by == approval.actor_id
                ):
                    yield self.violation(
                        "approver approved the contract version being relied on",
                        approval.id,
                        version.id,
                    )
            delegation = graph.get(Delegation, approval.delegation_id)
            if delegation is not None and delegation.granted_by == approval.actor_id:
                yield self.violation(
                    "approver granted their own delegation", approval.id, delegation.id
                )


class Staleness(BaseInvariant):
    code = "I7"
    title = "A decision references the current run, not a superseded one"

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]:
        superseded = {
            run.supersedes_id
            for run in graph.all(ReconciliationRun)
            if run.supersedes_id is not None
        }
        for approval in graph.all(Approval):
            if approval.superseded_by is not None:
                continue
            run = index.runs_by_id.get(approval.run_id)
            if run is None:
                yield self.violation("approval references a missing run", approval.id)
                continue
            if run.status != RunStatus.COMPLETED:
                yield self.violation(
                    "approval references a run that is not completed",
                    approval.id,
                    run.id,
                )
            if run.status == RunStatus.SUPERSEDED or run.id in superseded:
                yield self.violation(
                    "approval references a superseded run", approval.id, run.id
                )
            result = graph.get(LineResult, approval.line_result_id)
            if result is None:
                continue
            latest = index.latest_run_by_line.get(result.invoice_line_id)
            if (
                latest is not None
                and latest.id != run.id
                and latest.created_at <= approval.decided_at
            ):
                yield self.violation(
                    "a newer run existed before the decision was made",
                    approval.id,
                    run.id,
                    latest.id,
                )
            if approval.decided_at < run.created_at:
                yield self.violation(
                    "approval predates the run it relies on", approval.id, run.id
                )


class ExportImmutability(BaseInvariant):
    code = "I8"
    title = "An export reproduces an approved snapshot and nothing else"

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]:
        for batch in graph.all(ExportBatch):
            if not batch.content_hash:
                yield self.violation("export batch has no content hash", batch.id)
            if not batch.signature:
                yield self.violation("export batch has no signature", batch.id)
            lines = tuple(
                line
                for line in graph.all(ExportLine)
                if line.export_batch_id == batch.id
            )
            currencies = {line.amount.currency for line in lines}
            if len(currencies) > 1:
                yield self.violation(
                    "export batch mixes currencies", batch.id, *sorted(currencies)
                )
            seen: set[str] = set()
            for line in lines:
                approval = graph.get(Approval, line.approval_id)
                if approval is None:
                    yield self.violation(
                        "export line references a missing approval", line.id
                    )
                    continue
                if approval.superseded_by is not None:
                    yield self.violation(
                        "export line references a superseded approval",
                        line.id,
                        approval.id,
                    )
                if line.amount != approval.amount:
                    yield self.violation(
                        "export amount differs from the approved amount",
                        line.id,
                        approval.id,
                        amount=line.amount,
                    )
                result = graph.get(LineResult, approval.line_result_id)
                if (
                    result is not None
                    and line.invoice_line_id != result.invoice_line_id
                ):
                    yield self.violation(
                        "export line and approval reference different invoice lines",
                        line.id,
                        approval.id,
                    )
                if batch.created_at < approval.decided_at:
                    yield self.violation(
                        "export predates the approval it contains",
                        batch.id,
                        approval.id,
                    )
                if approval.id in seen:
                    yield self.violation(
                        "the same approval appears twice in an export",
                        batch.id,
                        approval.id,
                    )
                seen.add(approval.id)


class AuditCompleteness(BaseInvariant):
    code = "I9"
    title = "Every decision and export has an append only audit record"

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]:
        for node in (*graph.all(Approval), *graph.all(ExportBatch)):
            events = index.audit_by_subject.get((type(node).__name__, node.id), ())
            if not events:
                yield self.violation(
                    "decision has no audit event", node.id, type(node).__name__
                )
                continue
            for event in events:
                if not event.after_hash:
                    yield self.violation(
                        "audit event has no after hash", event.id, node.id
                    )


class NoFraudAccusation(BaseInvariant):
    code = "I10"
    title = "Findings classify facts and never accuse a person of fraud"

    FORBIDDEN = ("fraud", "theft", "guilty", "criminal", "stolen", "overcharge")

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]:
        for finding in graph.all(Finding):
            text = finding.classification.lower()
            hits = tuple(term for term in self.FORBIDDEN if term in text)
            if hits:
                yield self.violation(
                    f"classification uses accusatory language {hits}",
                    finding.id,
                )


class AmountNonNegative(BaseInvariant):
    code = "I11"
    title = "No amount in the graph is negative"

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]:
        for node in graph:
            for field in fields(node):
                value = getattr(node, field.name)
                if isinstance(value, Money) and value.is_negative:
                    yield self.violation(
                        f"{field.name} is negative", node.id, amount=value
                    )


class CurrencyConsistency(BaseInvariant):
    code = "I12"
    title = "One currency flows through a contract, invoice, decision and export"

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]:
        for invoice in graph.all(Invoice):
            if invoice.total.currency != invoice.currency:
                yield self.violation(
                    "invoice total currency differs from the invoice currency",
                    invoice.id,
                    amount=invoice.total,
                )
            for contract in index.contracts_by_site_contractor.get(
                (invoice.site_id, invoice.contractor_id), ()
            ):
                if contract.currency != invoice.currency:
                    yield self.violation(
                        "contract currency differs from the invoice currency",
                        invoice.id,
                        contract.id,
                    )
            for line in index.invoice_lines_by_invoice.get(invoice.id, ()):
                if line.amount.currency != invoice.currency:
                    yield self.violation(
                        "invoice line amount currency differs from the invoice",
                        line.id,
                        amount=line.amount,
                    )
                if line.rate.currency != invoice.currency:
                    yield self.violation(
                        "invoice line rate currency differs from the invoice", line.id
                    )
                for result in index.line_results_by_invoice_line.get(line.id, ()):
                    for name in ("invoiced", "supported", "unverified"):
                        amount = getattr(result, name)
                        if amount.currency != invoice.currency:
                            yield self.violation(
                                f"line result {name} currency differs from the invoice",
                                result.id,
                                amount=amount,
                            )
                    if (
                        result.variance is not None
                        and result.variance.currency != invoice.currency
                    ):
                        yield self.violation(
                            "line result variance currency differs from the invoice",
                            result.id,
                            amount=result.variance,
                        )
                    for approval in index.approvals_by_line_result.get(result.id, ()):
                        if approval.amount.currency != invoice.currency:
                            yield self.violation(
                                "approval currency differs from the invoice",
                                approval.id,
                                amount=approval.amount,
                            )
                        for export_line in index.export_lines_by_approval.get(
                            approval.id, ()
                        ):
                            if export_line.amount.currency != invoice.currency:
                                yield self.violation(
                                    "export currency differs from the invoice",
                                    export_line.id,
                                    amount=export_line.amount,
                                )


class FutureFact(BaseInvariant):
    code = "I13"
    title = "No fact is recorded after the verification instant"

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]:
        if index.as_of is None:
            return
        for node in graph:
            for field in fields(node):
                value = getattr(node, field.name)
                if isinstance(value, datetime) and value > index.as_of:
                    yield self.violation(
                        f"{field.name} is after the verification instant", node.id
                    )


class ReversalBound(BaseInvariant):
    code = "I14"
    title = "A reversal is bounded by the original approval and independent authority"

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]:
        for reversal in graph.all(Reversal):
            approval = graph.get(Approval, reversal.approval_id)
            if approval is None:
                yield self.violation(
                    "reversal references a missing approval", reversal.id
                )
                continue
            if reversal.amount.currency != approval.amount.currency:
                yield self.violation(
                    "reversal currency differs from the approval",
                    reversal.id,
                    approval.id,
                    amount=reversal.amount,
                )
                continue
            if reversal.amount > approval.amount:
                yield self.violation(
                    "reversal exceeds the original approval",
                    reversal.id,
                    approval.id,
                    amount=reversal.amount,
                )
            if reversal.status == ReversalStatus.APPROVED:
                if reversal.decided_by is None:
                    yield self.violation(
                        "approved reversal has no deciding actor", reversal.id
                    )
                elif reversal.decided_by == approval.actor_id:
                    yield self.violation(
                        "the original approver cannot reverse their own approval",
                        reversal.id,
                        approval.id,
                    )
                if not reversal.signature:
                    yield self.violation(
                        "approved reversal has no signature", reversal.id
                    )
                result = graph.get(LineResult, approval.line_result_id)
                line = (
                    graph.get(InvoiceLine, result.invoice_line_id) if result else None
                )
                invoice = graph.get(Invoice, line.invoice_id) if line else None
                if invoice is not None and reversal.decided_by == invoice.prepared_by:
                    yield self.violation(
                        "the invoice preparer cannot decide a reversal",
                        reversal.id,
                        invoice.id,
                    )
            if (
                reversal.status == ReversalStatus.REQUESTED
                and reversal.decided_by is not None
            ):
                yield self.violation(
                    "a requested reversal already has a deciding actor", reversal.id
                )
        for approval in graph.all(Approval):
            reversals = index.reversals_by_approval.get(approval.id, ())
            approved = tuple(
                reversal
                for reversal in reversals
                if reversal.status == ReversalStatus.APPROVED
            )
            if len(approved) > 1:
                yield self.violation(
                    "more than one approved reversal exists for an approval",
                    approval.id,
                    *[reversal.id for reversal in approved],
                )
            total = Money.zero(approval.amount.currency)
            for reversal in approved:
                if reversal.amount.currency == approval.amount.currency:
                    total = total + reversal.amount
            if total > approval.amount:
                yield self.violation(
                    "net approved amount would be negative", approval.id, amount=total
                )


class ValidationLadder(BaseInvariant):
    code = "I15"
    title = "A finding is validated by an independent actor with a differential proof"

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]:
        for validation in graph.all(FindingValidation):
            finding = graph.get(Finding, validation.finding_id)
            if finding is None:
                yield self.violation(
                    "validation references a missing finding", validation.id
                )
                continue
            if len(validation.rationale.strip()) < 3:
                yield self.violation(
                    "validation has no rationale", validation.id, finding.id
                )
            result = graph.get(LineResult, finding.line_result_id)
            run = index.runs_by_id.get(result.run_id) if result else None
            if (
                run is not None
                and run.created_by is not None
                and validation.validator_id == run.created_by
            ):
                yield self.violation(
                    "validator created the run being validated",
                    validation.id,
                    run.id,
                )
            if validation.status in (
                ValidationStatus.VALIDATED,
                ValidationStatus.CONFIRMED,
            ):
                amounts = (
                    validation.baseline_amount,
                    validation.contested_amount,
                    validation.differential_amount,
                )
                if any(amount is None for amount in amounts):
                    yield self.violation(
                        "a validated finding requires baseline, contested and "
                        "differential amounts",
                        validation.id,
                    )
                else:
                    baseline, contested, differential = amounts
                    if (
                        baseline.currency != contested.currency
                        or baseline.currency != differential.currency
                    ):
                        yield self.violation(
                            "the differential proof mixes currencies", validation.id
                        )
                    elif differential.amount != contested.amount - baseline.amount:
                        yield self.violation(
                            "differential amount is not contested minus baseline",
                            validation.id,
                            amount=differential,
                        )
            if validation.status == ValidationStatus.CONFIRMED:
                if not validation.signature:
                    yield self.violation(
                        "a confirmed validation has no signature", validation.id
                    )
                prior = tuple(
                    item
                    for item in index.validations_by_finding.get(finding.id, ())
                    if item.id != validation.id
                    and item.status == ValidationStatus.VALIDATED
                    and item.decided_at <= validation.decided_at
                )
                if not prior:
                    yield self.violation(
                        "confirmation requires an earlier validation",
                        validation.id,
                        finding.id,
                    )
        for finding_id, validations in index.validations_by_finding.items():
            active = tuple(
                validation
                for validation in validations
                if validation.superseded_by is None
            )
            if len(active) > 1:
                yield self.violation(
                    "more than one active validation exists for a finding",
                    finding_id,
                    *[validation.id for validation in active],
                )


class FindingRemediation(BaseInvariant):
    code = "I16"
    title = "Every high severity finding states a remediation"

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]:
        for finding in graph.all(Finding):
            if (
                finding.severity in (Severity.HIGH, Severity.BLOCKING)
                and not (finding.remediation or "").strip()
            ):
                yield self.violation(
                    "high severity finding has no remediation", finding.id
                )


class SuspectedDuplicateCandidate(BaseInvariant):
    code = "I17"
    title = "A suspected duplicate is a candidate and carries no quantified loss"

    def check(self, graph: AssuranceGraph, index: Index) -> Iterable[Violation]:
        for finding in graph.all(Finding):
            if "suspected duplicate candidate" not in finding.classification.lower():
                continue
            if finding.amount is not None:
                yield self.violation(
                    "a suspected duplicate candidate carries a quantified amount",
                    finding.id,
                    amount=finding.amount,
                )
            if not (finding.remediation or "").strip():
                yield self.violation(
                    "a suspected duplicate candidate has no remediation",
                    finding.id,
                )


DEFAULT_INVARIANTS: tuple[Invariant, ...] = (
    RateUniqueness(),
    EvidenceConservation(),
    NoDoubleClaim(),
    SupportBound(),
    ApprovalBound(),
    SeparationOfDuties(),
    Staleness(),
    ExportImmutability(),
    AuditCompleteness(),
    NoFraudAccusation(),
    AmountNonNegative(),
    CurrencyConsistency(),
    FutureFact(),
    ReversalBound(),
    ValidationLadder(),
    FindingRemediation(),
    SuspectedDuplicateCandidate(),
)
