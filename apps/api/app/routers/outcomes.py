"""Traceable mathematical outcomes and human-readable/machine-readable output."""

import json
from collections import Counter
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.currencies import amount_quantum
from app.db import get_db
from app.http_digest import digest_fields
from app.models import (
    Approval,
    Contract,
    Contractor,
    Dispute,
    ImportBatch,
    Invoice,
    ReconciliationRun,
    Reversal,
    WorkRecord,
)
from app.routers.ingestion import csv_bytes
from app.routers.payment_assurance import (
    NON_AUTHORISATION_STATEMENT,
    assess_line,
    derive_disposition,
)
from app.routers.persistence import _run_out, _trusted
from app.services.access import entity_scope, fields

router = APIRouter(tags=["mathematical outcomes"])

ZERO = Decimal(0)


def amount(value, currency="USD"):
    return format(Decimal(value).quantize(amount_quantum(currency)), "f")


def outcome_report(db, run):
    if not _trusted(run):
        raise HTTPException(
            409,
            "The run lacks trusted provenance and cannot produce a calculation report",
        )
    data = _run_out(db, run)
    invoice = db.get(Invoice, run.invoice_id)
    contract = db.get(Contract, invoice.contract_id)
    supplier = db.get(Contractor, invoice.contractor_id)
    snapshots = {
        row["invoice_line"]["id"]: row for row in data["input_snapshot"]["lines"]
    }
    columns = (
        "invoiced_amount",
        "supported_amount",
        "unverified_amount",
        "quantified_variance",
        "approved_amount",
    )
    totals = {column: Decimal(0) for column in columns}
    lines = []
    for result in data["results"]:
        snapshot = snapshots[result["invoice_line_id"]]
        source = snapshot["invoice_line"]
        terms = snapshot.get("contract")
        rate = (
            next(
                (r for r in terms["rates"] if r["work_code"] == source["work_code"]),
                None,
            )
            if terms
            else None
        )
        quantity, price = Decimal(source["quantity"]), Decimal(source["unit_price"])
        allocated = Decimal(snapshot["allocated_quantity"])
        eligible = min(quantity, allocated)
        if rate and rate.get("cap_hours") is not None:
            eligible = min(eligible, Decimal(rate["cap_hours"]))
        determined = Decimal(result["unverified_amount"]) == 0
        if not determined:
            eligible = Decimal(0)
        rate_value = Decimal(rate["rate"]) if rate else None
        currency = invoice.currency or "USD"
        unit = source.get("unit") or (rate.get("unit") if rate else None) or "units"
        steps = [
            {
                "label": "Invoiced",
                "formula": f"{quantity} {unit} × {currency} {price}/{unit}",
                "value": amount(result["invoiced_amount"], currency),
                "unit": currency,
            },
            {
                "label": "Verified quantity considered",
                "formula": "Independently attested quantity considered in this frozen assessment",
                "value": str(allocated),
                "unit": unit,
            },
            {
                "label": "Eligible quantity",
                "formula": f"min(invoiced {quantity}, allocated {allocated}"
                + (
                    f", cap {rate['cap_hours']}"
                    if rate and rate.get("cap_hours") is not None
                    else ""
                )
                + ")",
                "value": str(eligible),
                "unit": unit,
            },
            {
                "label": "Provisionally supported",
                "formula": f"min(invoiced, {eligible} {unit} × {currency} {rate_value}/{unit})"
                if determined and rate
                else "Undetermined: approved terms and unique attested evidence are required",
                "value": amount(result["supported_amount"], currency),
                "unit": currency,
            },
            {
                "label": "Quantified variance",
                "formula": "max(invoiced − provisionally supported, 0), counted once"
                if determined
                else "Undetermined; the amount is classified as unverified",
                "value": amount(result["quantified_variance"], currency),
                "unit": currency,
            },
            {
                "label": "Unverified",
                "formula": "Invoiced amount requiring approved terms or resolved evidence"
                if not determined
                else "No unresolved source balance on this line",
                "value": amount(result["unverified_amount"], currency),
                "unit": currency,
            },
            {
                "label": "Approved",
                "formula": "Distinct finance approver's immutable decision",
                "value": amount(result["approved_amount"], currency),
                "unit": currency,
            },
        ]
        evidence = []
        for frozen in snapshot["evidence"]:
            work = db.get(WorkRecord, frozen["id"])
            batch = (
                db.get(ImportBatch, work.import_batch_id)
                if work and work.import_batch_id
                else None
            )
            evidence.append(
                {
                    **frozen,
                    "import_file": fields(batch, "id", "filename", "sha256")
                    if batch
                    else None,
                }
            )
        decision = (
            db.query(Approval)
            .filter_by(run_id=run.id, invoice_line_id=source["id"])
            .first()
        )
        line_reversals = (
            db.query(Reversal)
            .filter_by(approval_id=decision.id, status="approved")
            .all()
            if decision
            else []
        )
        reversed_amount = sum((row.amount for row in line_reversals), Decimal(0))
        dispute = (
            db.query(Dispute)
            .filter_by(invoice_line_id=source["id"])
            .order_by(Dispute.opened_at.desc())
            .first()
        )
        has_open_dispute = bool(
            dispute
            and dispute.status
            in ("open", "evidence_requested", "under_review", "escalated")
        )
        supported_amount = Decimal(result["supported_amount"])
        unverified_amount = Decimal(result["unverified_amount"])
        variance_amount = Decimal(result["quantified_variance"])
        approved_amount = Decimal(result["approved_amount"])
        assessment_status = assess_line(
            trusted=True,
            supported=supported_amount,
            unverified=unverified_amount,
            variance=variance_amount,
            findings_count=sum(
                1
                for finding in (result.get("findings") or [])
                if finding.get("severity") != "info"
            ),
            has_open_dispute=has_open_dispute,
        )
        disposition = derive_disposition(
            trusted=True,
            supported=supported_amount,
            unverified=unverified_amount,
            variance=variance_amount,
            approval_decision=decision.decision if decision else None,
            approved_amount=approved_amount,
            reversed_amount=reversed_amount,
            has_open_dispute=has_open_dispute,
        )
        tax_treatment = (terms or {}).get("tax_treatment", "none") or "none"
        tax_rate = Decimal(str((terms or {}).get("tax_rate_percent") or 0)) / Decimal(
            100
        )
        if supported_amount == ZERO or tax_treatment == "none" or tax_rate == ZERO:
            tax_amount = Decimal(0)
            supported_ex_tax = supported_amount
            gross_supported = supported_amount
        elif tax_treatment == "inclusive":
            gross_supported = supported_amount
            supported_ex_tax = (gross_supported / (Decimal(1) + tax_rate)).quantize(
                amount_quantum(currency)
            )
            tax_amount = gross_supported - supported_ex_tax
        else:
            supported_ex_tax = supported_amount
            tax_amount = (supported_amount * tax_rate).quantize(
                amount_quantum(currency)
            )
            gross_supported = supported_ex_tax + tax_amount
        if tax_treatment != "none":
            steps.append(
                {
                    "label": "Tax decomposition",
                    "formula": (
                        f"{tax_treatment} at {Decimal(str((terms or {}).get('tax_rate_percent') or 0))}% "
                        f"reported separately from the supported amount basis"
                    ),
                    "value": amount(tax_amount, currency),
                    "unit": currency,
                }
            )
        minimum_applied = any(
            finding.get("rule_code") == "R009"
            for finding in (result.get("findings") or [])
        )
        for column in columns:
            totals[column] += Decimal(result[column])
        lines.append(
            {
                **result,
                "invoice_source": source,
                "contract_source": terms,
                "evidence_sources": evidence,
                "calculation_steps": steps,
                "variance_determined": determined,
                "supported_quantity": format(eligible.normalize(), "f")
                if eligible
                else "0",
                "assessment_status": assessment_status,
                "disposition": disposition,
                "tax_treatment": tax_treatment,
                "tax_amount": amount(tax_amount, currency),
                "supported_ex_tax_amount": amount(supported_ex_tax, currency),
                "gross_supported_amount": amount(gross_supported, currency),
                "minimum_applied": minimum_applied,
                "reversed_amount": amount(reversed_amount, currency),
                "reversals": [
                    fields(
                        row,
                        "id",
                        "amount",
                        "currency",
                        "status",
                        "decision_reason",
                    )
                    for row in line_reversals
                ],
                "dispute": fields(dispute, "id", "status", "amount", "resolution")
                if dispute
                else None,
                "eligible_unapproved": amount(
                    max(
                        Decimal(0),
                        Decimal(result["supported_amount"])
                        - Decimal(result["approved_amount"]),
                    ),
                    currency,
                ),
                "decision_source": fields(
                    decision,
                    "id",
                    "approver_id",
                    "decision",
                    "amount",
                    "reason",
                    "created_at",
                )
                if decision
                else None,
                "conservation_valid": Decimal(result["invoiced_amount"])
                == sum(
                    (
                        Decimal(result[k])
                        for k in (
                            "supported_amount",
                            "unverified_amount",
                            "quantified_variance",
                        )
                    ),
                    Decimal(0),
                ),
            }
        )
    source_file = (
        db.get(ImportBatch, invoice.import_batch_id)
        if invoice.import_batch_id
        else None
    )
    currency = invoice.currency or "USD"
    return {
        "run_id": run.id,
        "invoice_id": invoice.id,
        "invoice_reference": invoice.supplier_invoice_no,
        "org_id": invoice.org_id,
        "site_id": invoice.site_id,
        "period_start": fields(invoice, "period_start")["period_start"],
        "period_end": fields(invoice, "period_end")["period_end"],
        "run_completed_at": fields(run, "completed_at")["completed_at"],
        "contract": fields(contract, "id", "title") if contract else None,
        "contractor": fields(supplier, "id", "name") if supplier else None,
        "source_file": fields(source_file, "id", "filename", "sha256")
        if source_file
        else None,
        "currency": currency,
        "rule_set_version": run.rule_set_version,
        "input_hash": run.input_hash,
        "is_current": run.is_current,
        "totals": {key: amount(value, currency) for key, value in totals.items()},
        "assessment_counts": dict(Counter(line["assessment_status"] for line in lines)),
        "disposition_counts": dict(Counter(line["disposition"] for line in lines)),
        "scope_and_limitations": {
            "scope": "One invoice assessed in one frozen trusted reconciliation run.",
            "assumptions": [
                "Supported amounts require approved terms effective on the service date and uniquely allocated attested evidence.",
                "Missing or ambiguous evidence stays unverified and is never treated as a proven overcharge.",
            ],
            "exclusions": [
                "Tax, minimum charges, standby pricing, escalation and complex variations remain outside supported pricing policy until separately implemented."
            ],
            "data_gaps": {
                "lines_without_evidence": sum(
                    1 for line in lines if not line["evidence_sources"]
                ),
                "lines_not_determined": sum(
                    1 for line in lines if not line["variance_determined"]
                ),
            },
            "credited_or_recovered_note": (
                "No payment or credit receipt is modelled. Approved reversals "
                "are approval corrections and are not cash recoveries."
            ),
            "non_authorisation_statement": NON_AUTHORISATION_STATEMENT,
        },
        "non_authorisation_statement": NON_AUTHORISATION_STATEMENT,
        "conservation_formula": "Invoiced = provisionally supported + unverified + quantified variance. Approved is a subset of supported.",
        "lines": lines,
    }


@router.get("/reconciliation/runs/{run_id}/outcomes")
def outcomes(
    run_id: str, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    return outcome_report(db, entity_scope(db, user, db.get(ReconciliationRun, run_id)))


@router.get("/reconciliation/runs/{run_id}/report")
def download_report(
    run_id: str,
    format: Literal["json", "csv"] = "csv",
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = outcome_report(
        db, entity_scope(db, user, db.get(ReconciliationRun, run_id))
    )
    if format == "json":
        content, mime = json.dumps(report, indent=2).encode(), "application/json"
    else:
        headers = [
            "invoice_reference",
            "invoice_line_id",
            "work_reference",
            "invoiced_amount",
            "supported_amount",
            "unverified_amount",
            "quantified_variance",
            "variance_determined",
            "approved_amount",
            "eligible_unapproved",
            "assessment_status",
            "disposition",
            "reversed_amount",
            "claimed_quantity",
            "supported_quantity",
            "unit",
            "currency",
            "run_id",
            "input_hash",
        ]
        rows = [
            [
                report["invoice_reference"],
                row["invoice_line_id"],
                row["invoice_source"].get("work_reference", ""),
                row["invoiced_amount"],
                row["supported_amount"],
                row["unverified_amount"],
                row["quantified_variance"],
                row["variance_determined"],
                row["approved_amount"],
                row["eligible_unapproved"],
                row["assessment_status"],
                row["disposition"],
                row["reversed_amount"],
                row["invoice_source"].get("quantity", ""),
                row["supported_quantity"],
                row["invoice_source"].get("unit", ""),
                report["currency"],
                run_id,
                report["input_hash"],
            ]
            for row in report["lines"]
        ]
        content, mime = csv_bytes(headers, rows), "text/csv"
    return Response(
        content,
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="reconciliation-{run_id}.{format}"',
            **digest_fields(content),
        },
    )
