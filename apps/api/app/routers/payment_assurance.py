"""Unified payment assurance report and disposition register.

Each invoice line receives one PRD assessment status describing what the
evidence supports and one disposition derived from recorded lifecycle
events. Reversals are approval corrections, not cash recoveries, because
no payment or credit receipt is modelled. Planned work package quantity
never prices a line.
"""

import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.currencies import CurrencyError, amount_quantum
from app.db import get_db
from app.models import (
    Approval,
    ChangeRequest,
    ClarificationRequest,
    Dispute,
    Finding,
    Invoice,
    InvoiceLine,
    ReconciliationLineResult,
    ReconciliationRun,
    Reversal,
)
from app.routers.persistence import _trusted
from app.services.access import fields, scope

router = APIRouter(tags=["payment assurance"])

ZERO = Decimal(0)
REPORT_LIMIT = 1000
TREND_MONTHS = 6

ASSESSMENT_STATUSES = (
    "supported_by_available_evidence",
    "supported_with_exceptions",
    "requires_investigation",
    "insufficient_supporting_evidence",
)
DISPOSITION_STATUSES = (
    "accepted",
    "adjusted",
    "disputed",
    "awaiting_evidence",
    "unresolved",
)
OPEN_DISPUTE_STATUSES = ("open", "evidence_requested", "under_review", "escalated")

NON_AUTHORISATION_STATEMENT = (
    "MineAssure does not authorise payment. Approved amounts are reviewed "
    "costs for the project finance process, and payment remains external."
)


def _quantity(value) -> str:
    quantity = value or ZERO
    return format(quantity.normalize(), "f") if quantity else "0"


def _money(value, currency: str) -> str:
    try:
        quantum = amount_quantum(currency)
    except CurrencyError:
        quantum = Decimal("0.01")
    return format((value or ZERO).quantize(quantum), "f")


def assess_line(
    *,
    trusted: bool,
    supported: Decimal,
    unverified: Decimal,
    variance: Decimal,
    findings_count: int,
    has_open_dispute: bool,
) -> str:
    if not trusted or (supported == ZERO and unverified > ZERO):
        return "insufficient_supporting_evidence"
    if has_open_dispute:
        return "requires_investigation"
    if findings_count and variance == ZERO and unverified == ZERO and supported > ZERO:
        return "requires_investigation"
    if variance > ZERO or unverified > ZERO or findings_count:
        return "supported_with_exceptions"
    if supported > ZERO:
        return "supported_by_available_evidence"
    return "insufficient_supporting_evidence"


def derive_disposition(
    *,
    trusted: bool,
    supported: Decimal,
    unverified: Decimal,
    variance: Decimal,
    approval_decision: str | None,
    approved_amount: Decimal,
    reversed_amount: Decimal,
    has_open_dispute: bool,
) -> str:
    if has_open_dispute:
        return "disputed"
    if approval_decision == "approved":
        if (
            reversed_amount > ZERO
            or approved_amount != supported
            or variance > ZERO
            or unverified > ZERO
        ):
            return "adjusted"
        return "accepted"
    if approval_decision == "rejected":
        return "unresolved"
    if not trusted or unverified > ZERO:
        return "awaiting_evidence"
    return "unresolved"


def _empty_totals() -> dict[str, Decimal]:
    return {
        "invoiced_amount": ZERO,
        "supported_amount": ZERO,
        "unverified_amount": ZERO,
        "quantified_variance": ZERO,
        "approved_amount": ZERO,
        "reversed_amount": ZERO,
        "net_approved_amount": ZERO,
        "disputed_amount": ZERO,
    }


def _format_totals(totals: dict[str, Decimal], currency: str) -> dict[str, str]:
    return {key: _money(value, currency) for key, value in totals.items()}


def _approval_out(row) -> dict | None:
    if row is None:
        return None
    return fields(
        row,
        "id",
        "decision",
        "amount",
        "reason",
        "approver_id",
        "created_at",
        "version",
    )


def _reversal_out(row) -> dict:
    return fields(
        row,
        "id",
        "approval_id",
        "amount",
        "currency",
        "status",
        "reason",
        "requested_by",
        "requested_at",
        "decided_by",
        "decision_reason",
    )


def _dispute_out(row) -> dict | None:
    if row is None:
        return None
    return fields(
        row,
        "id",
        "status",
        "amount",
        "currency",
        "resolution",
        "opened_by",
        "opened_at",
        "resolved_at",
    )


def _snapshot_quantities(run) -> dict[str, Decimal]:
    if run is None or not _trusted(run):
        return {}
    try:
        snapshot = json.loads(run.input_snapshot or "{}")
    except (ValueError, TypeError):
        return {}
    quantities = {}
    for entry in snapshot.get("lines", []):
        line = entry.get("invoice_line") or {}
        line_id = line.get("id")
        if line_id:
            quantities[line_id] = Decimal(str(entry.get("allocated_quantity") or 0))
    return quantities


def _linked_governance(
    db: Session, contract_id, work_code, invoice_line_id: str
) -> dict:
    change_requests = []
    if contract_id:
        query = db.query(ChangeRequest).filter_by(contract_id=contract_id)
        if work_code:
            query = query.filter_by(affected_work_code=work_code)
        for row in query.order_by(ChangeRequest.created_at.desc()).limit(25):
            change_requests.append(
                fields(
                    row,
                    "id",
                    "title",
                    "status",
                    "category",
                    "affected_work_code",
                    "resulting_version_id",
                    "decision_at",
                )
            )
    clarifications = [
        fields(
            row,
            "id",
            "subject",
            "status",
            "category",
            "resolution_summary",
            "resolved_at",
        )
        for row in db.query(ClarificationRequest)
        .filter_by(invoice_line_id=invoice_line_id)
        .order_by(ClarificationRequest.created_at.desc())
        .limit(25)
    ]
    return {"change_requests": change_requests, "clarifications": clarifications}


def _build_register(db: Session, org_id: str, site_id: str) -> dict:
    invoices = (
        db.query(Invoice)
        .filter_by(org_id=org_id, site_id=site_id)
        .order_by(Invoice.supplier_invoice_no, Invoice.id)
        .all()
    )
    invoice_by_id = {invoice.id: invoice for invoice in invoices}
    invoice_ids = list(invoice_by_id)
    lines = []
    if invoice_ids:
        lines = (
            db.query(InvoiceLine)
            .join(Invoice, InvoiceLine.invoice_id == Invoice.id)
            .filter(Invoice.org_id == org_id, Invoice.site_id == site_id)
            .order_by(
                Invoice.supplier_invoice_no,
                InvoiceLine.line_no,
                InvoiceLine.id,
            )
            .all()
        )

    current_runs: dict[str, ReconciliationRun] = {}
    if invoice_ids:
        for run in (
            db.query(ReconciliationRun)
            .filter(
                ReconciliationRun.invoice_id.in_(invoice_ids),
                ReconciliationRun.is_current.is_(True),
            )
            .all()
        ):
            current_runs[run.invoice_id] = run

    trusted_runs = {
        invoice_id: run for invoice_id, run in current_runs.items() if _trusted(run)
    }
    run_ids = [run.id for run in trusted_runs.values()]

    results: dict[tuple[str, str], ReconciliationLineResult] = {}
    if run_ids:
        for row in (
            db.query(ReconciliationLineResult)
            .filter(ReconciliationLineResult.run_id.in_(run_ids))
            .all()
        ):
            results[(row.run_id, row.invoice_line_id)] = row

    findings_by_line: dict[str, list[dict]] = {}
    if run_ids:
        for row in (
            db.query(Finding)
            .filter(Finding.run_id.in_(run_ids))
            .order_by(Finding.invoice_line_id, Finding.rule_code)
            .all()
        ):
            findings_by_line.setdefault(row.invoice_line_id, []).append(
                fields(
                    row,
                    "id",
                    "rule_code",
                    "severity",
                    "status",
                    "message",
                    "quantified_amount",
                )
            )

    approvals: dict[tuple[str, str], Approval] = {}
    if run_ids:
        for row in db.query(Approval).filter(Approval.run_id.in_(run_ids)).all():
            approvals[(row.run_id, row.invoice_line_id)] = row

    reversals_by_approval: dict[str, list[Reversal]] = {}
    approval_ids = [approval.id for approval in approvals.values()]
    if approval_ids:
        for row in (
            db.query(Reversal)
            .filter(
                Reversal.approval_id.in_(approval_ids),
                Reversal.status == "approved",
            )
            .all()
        ):
            reversals_by_approval.setdefault(row.approval_id, []).append(row)

    disputes: dict[str, Dispute] = {}
    if lines:
        for row in (
            db.query(Dispute)
            .filter(Dispute.invoice_line_id.in_([line.id for line in lines]))
            .order_by(Dispute.opened_at.desc())
            .all()
        ):
            disputes.setdefault(row.invoice_line_id, row)

    snapshot_quantities = {
        run.invoice_id: _snapshot_quantities(run) for run in trusted_runs.values()
    }

    totals_by_currency: dict[str, dict[str, Decimal]] = {}
    disposition_counts = {status: 0 for status in DISPOSITION_STATUSES}
    disposition_invoiced: dict[str, dict[str, Decimal]] = {
        status: {} for status in DISPOSITION_STATUSES
    }
    disposition_approved: dict[str, dict[str, Decimal]] = {
        status: {} for status in DISPOSITION_STATUSES
    }
    assessment_counts = {status: 0 for status in ASSESSMENT_STATUSES}
    coverage = {
        "line_count": 0,
        "trusted_lines": 0,
        "evidenced_lines": 0,
        "determined_lines": 0,
        "approved_lines": 0,
        "disputed_lines": 0,
        "reversed_lines": 0,
    }
    gaps = {
        "lines_without_current_run": 0,
        "lines_with_untrusted_current_run": 0,
        "lines_without_current_result": 0,
    }
    trends_map: dict[tuple[str, str], dict[str, Decimal]] = {}
    register = []

    for line in lines:
        invoice = invoice_by_id[line.invoice_id]
        currency = invoice.currency or "USD"
        run = current_runs.get(invoice.id)
        trusted = run is not None and _trusted(run)
        result = results.get((run.id, line.id)) if trusted and run else None
        if run is None:
            gaps["lines_without_current_run"] += 1
        elif not trusted:
            gaps["lines_with_untrusted_current_run"] += 1
        elif result is None:
            gaps["lines_without_current_result"] += 1

        invoiced = (result.invoiced_amount if result else line.amount) or ZERO
        supported = (result.supported_amount or ZERO) if result else ZERO
        unverified = (result.unverified_amount or ZERO) if result else invoiced
        variance = (result.quantified_variance or ZERO) if result else ZERO
        approval = approvals.get((run.id, line.id)) if run and trusted else None
        approved_amount = (
            approval.amount if approval and approval.decision == "approved" else ZERO
        )
        line_reversals = reversals_by_approval.get(approval.id, []) if approval else []
        reversed_amount = sum((row.amount for row in line_reversals), ZERO)
        dispute = disputes.get(line.id)
        has_open_dispute = (
            dispute is not None and dispute.status in OPEN_DISPUTE_STATUSES
        )
        findings = findings_by_line.get(line.id, []) if trusted else []
        assessment = assess_line(
            trusted=trusted and result is not None,
            supported=supported,
            unverified=unverified,
            variance=variance,
            findings_count=sum(
                1 for finding in findings if finding.get("severity") != "info"
            ),
            has_open_dispute=has_open_dispute,
        )
        disposition = derive_disposition(
            trusted=trusted and result is not None,
            supported=supported,
            unverified=unverified,
            variance=variance,
            approval_decision=approval.decision if approval else None,
            approved_amount=approved_amount,
            reversed_amount=reversed_amount,
            has_open_dispute=has_open_dispute,
        )

        totals = totals_by_currency.setdefault(currency, _empty_totals())
        totals["invoiced_amount"] += invoiced
        totals["supported_amount"] += supported
        totals["unverified_amount"] += unverified
        totals["quantified_variance"] += variance
        totals["approved_amount"] += approved_amount
        totals["reversed_amount"] += reversed_amount
        totals["net_approved_amount"] += approved_amount - reversed_amount
        if has_open_dispute and dispute is not None:
            totals["disputed_amount"] += dispute.amount or ZERO

        coverage["line_count"] += 1
        if trusted and result is not None:
            coverage["trusted_lines"] += 1
            if result.evidence_refs:
                coverage["evidenced_lines"] += 1
            if unverified == ZERO:
                coverage["determined_lines"] += 1
        if approval is not None and approval.decision == "approved":
            coverage["approved_lines"] += 1
        if has_open_dispute:
            coverage["disputed_lines"] += 1
        if reversed_amount > ZERO:
            coverage["reversed_lines"] += 1

        disposition_counts[disposition] += 1
        disposition_invoiced[disposition][currency] = (
            disposition_invoiced[disposition].get(currency, ZERO) + invoiced
        )
        disposition_approved[disposition][currency] = (
            disposition_approved[disposition].get(currency, ZERO) + approved_amount
        )
        assessment_counts[assessment] += 1

        completed_at = run.completed_at if run else None
        if trusted and completed_at is not None:
            month = completed_at.strftime("%Y-%m")
            trend = trends_map.setdefault(
                (month, currency),
                {
                    "invoiced_amount": ZERO,
                    "supported_amount": ZERO,
                    "approved_amount": ZERO,
                    "reversed_amount": ZERO,
                },
            )
            trend["invoiced_amount"] += invoiced
            trend["supported_amount"] += supported
            trend["approved_amount"] += approved_amount
            trend["reversed_amount"] += reversed_amount

        supported_quantity = (
            snapshot_quantities.get(invoice.id, {}).get(line.id, ZERO)
            if trusted and result is not None
            else ZERO
        )
        register.append(
            {
                "invoice_id": invoice.id,
                "invoice_line_id": line.id,
                "supplier_invoice_no": invoice.supplier_invoice_no,
                "contractor_id": invoice.contractor_id,
                "contract_id": invoice.contract_id,
                "period_start": fields(invoice, "period_start")["period_start"],
                "period_end": fields(invoice, "period_end")["period_end"],
                "currency": currency,
                "work_code": line.work_code,
                "unit": line.unit,
                "service_date": fields(line, "service_date")["service_date"],
                "claimed_quantity": _quantity(line.quantity),
                "claimed_unit_price": _money(line.unit_price, currency),
                "supported_quantity": _quantity(supported_quantity),
                "assessment_status": assessment,
                "disposition": disposition,
                "invoiced_amount": _money(invoiced, currency),
                "supported_amount": _money(supported, currency),
                "unverified_amount": _money(unverified, currency),
                "quantified_variance": _money(variance, currency),
                "approved_amount": _money(approved_amount, currency),
                "reversed_amount": _money(reversed_amount, currency),
                "net_approved_amount": _money(
                    approved_amount - reversed_amount, currency
                ),
                "disputed_amount": _money(
                    dispute.amount or ZERO if dispute and has_open_dispute else ZERO,
                    currency,
                ),
                "run_id": run.id if trusted else None,
                "rule_set_version": run.rule_set_version if trusted else None,
                "input_hash": run.input_hash if trusted else None,
                "findings": findings,
                "decision": _approval_out(approval),
                "reversals": [_reversal_out(row) for row in line_reversals],
                "dispute": _dispute_out(dispute),
                "governance": _linked_governance(
                    db, invoice.contract_id, line.work_code, line.id
                ),
            }
        )

    trends = []
    if trends_map:
        months = sorted({month for month, _currency in trends_map})
        # Keep only the latest TREND_MONTHS calendar months present in the
        # retained window anchored at the newest completed trusted run.
        months = months[-TREND_MONTHS:]
        for month, currency in sorted(trends_map):
            if month not in months:
                continue
            values = trends_map[(month, currency)]
            trends.append(
                {
                    "month": month,
                    "currency": currency,
                    **{key: _money(value, currency) for key, value in values.items()},
                }
            )

    def _by_currency(amounts: dict[str, Decimal]) -> dict[str, str]:
        return {
            currency: _money(amount, currency)
            for currency, amount in sorted(amounts.items())
            if amount != ZERO
        }

    return {
        "org_id": org_id,
        "site_id": site_id,
        "as_of": datetime.now(UTC).isoformat(),
        "currency_codes": sorted(totals_by_currency),
        "coverage": {
            **coverage,
            "evidence_coverage_percent": _coverage_percent(
                coverage["evidenced_lines"], coverage["line_count"]
            ),
            "determination_coverage_percent": _coverage_percent(
                coverage["determined_lines"], coverage["line_count"]
            ),
            "approval_coverage_percent": _coverage_percent(
                coverage["approved_lines"], coverage["line_count"]
            ),
        },
        "totals_by_currency": {
            currency: _format_totals(totals, currency)
            for currency, totals in sorted(totals_by_currency.items())
        },
        "assessment_by_status": {
            status: {"line_count": assessment_counts[status]}
            for status in ASSESSMENT_STATUSES
        },
        "disposition_by_status": {
            status: {
                "line_count": disposition_counts[status],
                "invoiced_by_currency": _by_currency(disposition_invoiced[status]),
                "approved_by_currency": _by_currency(disposition_approved[status]),
            }
            for status in DISPOSITION_STATUSES
        },
        "register": register,
        "trends": trends,
        "scope_and_limitations": {
            "scope": (
                "All invoice lines in the scoped site are assessed against "
                "the current trusted reconciliation run where one exists."
            ),
            "assumptions": [
                "Supported amounts require an approved contract version effective on the service date and uniquely allocated attested evidence.",
                "Missing or ambiguous evidence stays unverified and is never treated as a proven overcharge.",
            ],
            "exclusions": [
                "Tax, minimum charges, standby pricing, escalation and complex variations remain outside supported pricing policy until separately implemented.",
                "Planned work package quantity does not price an invoice line.",
            ],
            "data_gaps": gaps,
            "credited_or_recovered_note": (
                "No payment or credit receipt is modelled, so credited or "
                "recovered cash is never derived. Approved reversals are "
                "corrections of approvals and are reported separately."
            ),
            "non_authorisation_statement": NON_AUTHORISATION_STATEMENT,
        },
    }


def _coverage_percent(part: int, whole: int) -> str:
    if whole <= 0:
        return "0.00"
    return str(
        (Decimal(part) / Decimal(whole) * Decimal(100)).quantize(Decimal("0.01"))
    )


def _filter_register(rows: list[dict], **criteria) -> list[dict]:
    filtered = rows
    disposition = criteria.get("disposition")
    assessment = criteria.get("assessment_status")
    currency = criteria.get("currency")
    if disposition:
        filtered = [row for row in filtered if row["disposition"] == disposition]
    if assessment:
        filtered = [row for row in filtered if row["assessment_status"] == assessment]
    if currency:
        filtered = [row for row in filtered if row["currency"] == currency]
    return filtered


@router.get("/payment-assurance/report")
def payment_assurance_report(
    org_id: str,
    site_id: str,
    disposition: Literal[
        "accepted",
        "adjusted",
        "disputed",
        "awaiting_evidence",
        "unresolved",
    ]
    | None = None,
    assessment_status: Literal[
        "supported_by_available_evidence",
        "supported_with_exceptions",
        "requires_investigation",
        "insufficient_supporting_evidence",
    ]
    | None = None,
    currency: str | None = None,
    limit: int = Query(REPORT_LIMIT, ge=1, le=REPORT_LIMIT),
    offset: int = Query(0, ge=0),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    built = _build_register(db, org_id, site_id)
    filtered = _filter_register(
        built["register"],
        disposition=disposition,
        assessment_status=assessment_status,
        currency=currency,
    )
    return {
        **{key: value for key, value in built.items() if key != "register"},
        "count": len(filtered),
        "disposition": filtered[offset : offset + limit],
    }


@router.get("/payment-assurance/disposition")
def payment_assurance_disposition(
    org_id: str,
    site_id: str,
    status: Literal[
        "accepted",
        "adjusted",
        "disputed",
        "awaiting_evidence",
        "unresolved",
    ]
    | None = None,
    disposition: Literal[
        "accepted",
        "adjusted",
        "disputed",
        "awaiting_evidence",
        "unresolved",
    ]
    | None = None,
    assessment_status: Literal[
        "supported_by_available_evidence",
        "supported_with_exceptions",
        "requires_investigation",
        "insufficient_supporting_evidence",
    ]
    | None = None,
    currency: str | None = None,
    limit: int = Query(REPORT_LIMIT, ge=1, le=REPORT_LIMIT),
    offset: int = Query(0, ge=0),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Disposition register with filtering applied before pagination."""
    effective = disposition or status
    if status and disposition and status != disposition:
        raise HTTPException(422, "Status and disposition filters disagree")
    scope(db, user, org_id, site_id)
    built = _build_register(db, org_id, site_id)
    filtered = _filter_register(
        built["register"],
        disposition=effective,
        assessment_status=assessment_status,
        currency=currency,
    )
    return {
        "org_id": org_id,
        "site_id": site_id,
        "status": effective,
        "disposition_filter": effective,
        "count": len(filtered),
        "disposition": filtered[offset : offset + limit],
        "disposition_by_status": built["disposition_by_status"],
        "scope_and_limitations": built["scope_and_limitations"],
    }
