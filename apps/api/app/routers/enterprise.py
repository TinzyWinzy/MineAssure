"""Enterprise assurance endpoints: Decision History, What Changed, Executive
Dashboard, Contractor Performance, Exploration Traceability, What-If Scenarios,
Commercial Value/ROI, Investment Committee Reports, Entitlements, Interop,
Work-Type Configs, Outbox, and Synthetic SA Drilling Benchmark Demo.
"""

from __future__ import annotations

import hashlib
import html
import json
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import Field
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.benchmarks.sa_drilling import (
    CONTRACT_CURRENCY,
    CONTRACT_RATE,
    CONTRACT_UNIT,
    CONTRACT_WORK_CODE,
    SA_DRILLING_HOLES,
)
from app.currencies import CurrencyError, amount_quantum, normalize_currency
from app.db import get_db
from app.engine import ContractVersionInput, InvoiceLineInput, reconcile_line
from app.models import (
    Approval,
    AuditEvent,
    Contract,
    Contractor,
    ContractVersion,
    Dispute,
    Drillhole,
    ExplorationProgramme,
    Finding,
    GeologicalTarget,
    ICReport,
    Invoice,
    InvoiceLine,
    Membership,
    OutboxEvent,
    Project,
    RateLine,
    ReconciliationLineResult,
    ReconciliationRun,
    Reversal,
    TenantEntitlement,
    ValueOutcome,
    WebhookSubscription,
    WorkRecord,
    WorkTypeConfig,
)
from app.routers.domain import Scoped, StrictModel, Text, utc
from app.routers.persistence import _trusted
from app.services.access import audit, entity_scope, fields, scope
from app.work_types import WORK_TYPE_CATALOG, resolve_line_description

router = APIRouter(tags=["enterprise-assurance"])

ZERO = Decimal(0)
SCENARIO_WATERMARK = "Scenario analysis — not an approved financial decision."
OPEN_DISPUTE_STATUSES = ("open", "evidence_requested", "under_review", "escalated")


def _q(value: Decimal | str | int | None, currency: str = "USD") -> str:
    try:
        quantum = amount_quantum(currency)
    except CurrencyError:
        quantum = Decimal("0.01")
    d = Decimal(str(value)) if value is not None else ZERO
    return format(d.quantize(quantum), "f")


def _dt(value: datetime | str | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value)
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed
    return utc(value)


def _dec(value: object | None) -> Decimal:
    if value is None or value == "":
        return ZERO
    return Decimal(str(value))


def _snapshot_map(run: ReconciliationRun) -> tuple[bool, dict, dict[str, dict]]:
    trusted = _trusted(run)
    try:
        snapshot = json.loads(run.input_snapshot or "{}")
    except (ValueError, TypeError):
        return False, {}, {}
    by_line: dict[str, dict] = {}
    for entry in snapshot.get("lines", []):
        inv_line = entry.get("invoice_line") or {}
        lid = inv_line.get("id")
        if lid:
            by_line[lid] = entry
    return trusted, snapshot, by_line


def _parse_evidence_status(result: ReconciliationLineResult, snap_entry: dict) -> str:
    if result.evidence_status:
        return result.evidence_status
    if snap_entry.get("evidence_status"):
        return str(snap_entry["evidence_status"])
    ev = snap_entry.get("evidence") or []
    alloc = _dec(snap_entry.get("allocated_quantity"))
    inv_qty = _dec((snap_entry.get("invoice_line") or {}).get("quantity"))
    if not ev:
        return "quantity_unknown"
    if alloc <= ZERO:
        return "explicitly_zero"
    if alloc < inv_qty:
        return "partially_verified"
    return "fully_verified"


def _build_decision_reconstruction(db: Session, run: ReconciliationRun) -> dict:
    trusted, snapshot, snap_by_line = _snapshot_map(run)
    invoice = db.get(Invoice, run.invoice_id)
    currency = snapshot.get("currency") or (invoice.currency if invoice else "USD")
    results = db.query(ReconciliationLineResult).filter_by(run_id=run.id).all()
    findings = db.query(Finding).filter_by(run_id=run.id).all()
    findings_by_line: dict[str, list[dict]] = defaultdict(list)
    for f in findings:
        findings_by_line[f.invoice_line_id].append(
            fields(
                f,
                "id",
                "rule_code",
                "severity",
                "message",
                "quantified_amount",
                "status",
            )
        )
    approvals = (
        db.query(Approval).filter_by(run_id=run.id).order_by(Approval.created_at).all()
    )
    approvals_by_line: dict[str, list[dict]] = defaultdict(list)
    for a in approvals:
        approvals_by_line[a.invoice_line_id].append(
            fields(
                a,
                "id",
                "decision",
                "amount",
                "reason",
                "approver_id",
                "created_at",
                "version",
                "attestation_hash",
            )
        )
    reversals_out: list[dict] = []
    approval_ids = [a.id for a in approvals]
    if approval_ids:
        for rev in (
            db.query(Reversal).filter(Reversal.approval_id.in_(approval_ids)).all()
        ):
            reversals_out.append(
                fields(
                    rev,
                    "id",
                    "approval_id",
                    "amount",
                    "currency",
                    "status",
                    "reason",
                    "requested_by",
                    "decided_by",
                    "requested_at",
                    "decided_at",
                )
            )
    contract = db.get(Contract, invoice.contract_id) if invoice else None
    lines_db = (
        {
            l.id: l
            for l in db.query(InvoiceLine).filter_by(invoice_id=run.invoice_id).all()
        }
        if invoice
        else {}
    )
    totals = {
        "invoiced": ZERO,
        "supported": ZERO,
        "unverified": ZERO,
        "quantified_variance": ZERO,
        "approved": ZERO,
    }
    line_records = []
    for res in sorted(
        results,
        key=lambda r: (
            lines_db[r.invoice_line_id].line_no if r.invoice_line_id in lines_db else 0,
            r.invoice_line_id,
        ),
    ):
        snap_entry = snap_by_line.get(res.invoice_line_id, {})
        inv_line_snap = snap_entry.get("invoice_line") or {}
        line_db = lines_db.get(res.invoice_line_id)
        line_approvals = approvals_by_line.get(res.invoice_line_id, [])
        latest_app = line_approvals[-1] if line_approvals else None
        approved_amt = (
            _dec(latest_app["amount"])
            if latest_app and latest_app["decision"] == "approved"
            else ZERO
        )
        totals["invoiced"] += _dec(res.invoiced_amount)
        totals["supported"] += _dec(res.supported_amount)
        totals["unverified"] += _dec(res.unverified_amount)
        totals["quantified_variance"] += _dec(res.quantified_variance)
        totals["approved"] += approved_amt
        line_records.append(
            {
                "invoice_line_id": res.invoice_line_id,
                "line_no": line_db.line_no if line_db else None,
                "work_code": inv_line_snap.get("work_code")
                or (line_db.work_code if line_db else None),
                "work_reference": inv_line_snap.get("work_reference")
                or (line_db.work_reference if line_db else None),
                "description": line_db.description if line_db else None,
                "service_date": inv_line_snap.get("service_date"),
                "quantity": inv_line_snap.get("quantity"),
                "unit": inv_line_snap.get("unit"),
                "unit_price": inv_line_snap.get("unit_price"),
                "invoiced_amount": _q(res.invoiced_amount, currency),
                "supported_amount": _q(res.supported_amount, currency),
                "unverified_amount": _q(res.unverified_amount, currency),
                "quantified_variance": _q(res.quantified_variance, currency),
                "approved_amount": _q(approved_amt, currency),
                "evidence_status": _parse_evidence_status(res, snap_entry),
                "allocated_quantity": snap_entry.get("allocated_quantity", "0"),
                "explanation": res.explanation,
                "contract_snapshot": snap_entry.get("contract"),
                "evidence_snapshot": snap_entry.get("evidence", []),
                "findings": findings_by_line.get(res.invoice_line_id, []),
                "approvals": line_approvals,
            }
        )
    events = (
        db.query(AuditEvent)
        .filter(
            AuditEvent.org_id == run.org_id,
            AuditEvent.entity_id.in_([run.id, run.invoice_id]),
        )
        .order_by(AuditEvent.created_at)
        .limit(200)
        .all()
    )
    return {
        "run_id": run.id,
        "invoice_id": run.invoice_id,
        "supplier_invoice_no": invoice.supplier_invoice_no if invoice else None,
        "contract_id": invoice.contract_id if invoice else None,
        "contract_title": contract.title if contract else None,
        "currency": currency,
        "status": run.status,
        "is_current": bool(run.is_current),
        "version": run.version,
        "rule_set_version": run.rule_set_version,
        "created_at": (run.completed_at or run.started_at).isoformat()
        if (run.completed_at or run.started_at)
        else None,
        "snapshot_hash": run.input_hash,
        "snapshot_integrity": "verified" if trusted else "untrusted",
        "reconstructed_from_snapshot": trusted,
        "totals": {k: _q(v, currency) for k, v in totals.items()},
        "lines": line_records,
        "reversals": reversals_out,
        "timeline": [
            fields(
                e,
                "id",
                "action",
                "actor_id",
                "entity_type",
                "entity_id",
                "new_value",
                "created_at",
                "request_id",
            )
            for e in events
        ],
        "non_authorisation_statement": (
            "Historical reconstruction reflects frozen inputs at assessment time. "
            "Later edits to live records never alter this snapshot."
        ),
    }


# ============================================================
# 1. DECISION HISTORY & RECONSTRUCTION
# ============================================================


@router.get("/decision-history")
def list_decision_history(
    org_id: str,
    site_id: str,
    invoice_id: str | None = None,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    query = db.query(ReconciliationRun).filter_by(org_id=org_id, site_id=site_id)
    if invoice_id:
        query = query.filter_by(invoice_id=invoice_id)
    runs = (
        query.order_by(ReconciliationRun.started_at.desc(), ReconciliationRun.id)
        .limit(200)
        .all()
    )
    items = []
    for run in runs:
        invoice = db.get(Invoice, run.invoice_id)
        results = db.query(ReconciliationLineResult).filter_by(run_id=run.id).all()
        approvals = db.query(Approval).filter_by(run_id=run.id).all()
        currency = invoice.currency if invoice else "USD"
        items.append(
            {
                "run_id": run.id,
                "invoice_id": run.invoice_id,
                "supplier_invoice_no": invoice.supplier_invoice_no if invoice else None,
                "currency": currency,
                "status": run.status,
                "is_current": bool(run.is_current),
                "version": run.version,
                "rule_set_version": run.rule_set_version,
                "snapshot_integrity": "verified" if _trusted(run) else "untrusted",
                "snapshot_hash": run.input_hash,
                "created_at": (run.completed_at or run.started_at).isoformat()
                if (run.completed_at or run.started_at)
                else None,
                "line_count": len(results),
                "approval_count": len(approvals),
                "invoiced_amount": _q(
                    sum((_dec(r.invoiced_amount) for r in results), ZERO), currency
                ),
                "supported_amount": _q(
                    sum((_dec(r.supported_amount) for r in results), ZERO), currency
                ),
                "unverified_amount": _q(
                    sum((_dec(r.unverified_amount) for r in results), ZERO), currency
                ),
                "quantified_variance": _q(
                    sum((_dec(r.quantified_variance) for r in results), ZERO), currency
                ),
                "approved_amount": _q(
                    sum(
                        (_dec(a.amount) for a in approvals if a.decision == "approved"),
                        ZERO,
                    ),
                    currency,
                ),
            }
        )
    return items


@router.get("/decision-history/{run_id}")
def get_decision_history(
    run_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = entity_scope(db, user, db.get(ReconciliationRun, run_id))
    return _build_decision_reconstruction(db, run)


@router.get("/decision-history/{run_id}/report")
def export_decision_history_report(
    run_id: str,
    format: Literal["json", "html"] = "json",
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = entity_scope(db, user, db.get(ReconciliationRun, run_id))
    report = _build_decision_reconstruction(db, run)
    if format == "json":
        payload = json.dumps(report, indent=2, sort_keys=True, default=str)
        return Response(
            payload,
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="decision-history-{run.id}.json"'
            },
        )
    rows_html = "".join(
        f"<tr><td>{html.escape(str(line.get('work_reference') or line['invoice_line_id']))}</td>"
        f"<td>{html.escape(str(line.get('evidence_status') or ''))}</td>"
        f"<td style='text-align:right'>{html.escape(line['invoiced_amount'])}</td>"
        f"<td style='text-align:right'>{html.escape(line['supported_amount'])}</td>"
        f"<td style='text-align:right'>{html.escape(line['unverified_amount'])}</td>"
        f"<td style='text-align:right'>{html.escape(line['quantified_variance'])}</td>"
        f"<td style='text-align:right'>{html.escape(line['approved_amount'])}</td></tr>"
        for line in report["lines"]
    )
    doc = (
        f"<!doctype html><html><head><meta charset='utf-8'><title>Decision History {html.escape(run.id)}</title>"
        "<style>body{font-family:system-ui,sans-serif;margin:2rem;color:#1b241c}"
        "table{width:100%;border-collapse:collapse;margin-top:1rem}"
        "th,td{border:1px solid #d4dcd0;padding:8px;font-size:13px}th{background:#f3f6f1;text-align:left}</style></head>"
        f"<body><h1>MineAssure — Historical Decision Report</h1>"
        f"<p><strong>Run:</strong> {html.escape(run.id)} | <strong>Invoice:</strong> {html.escape(str(report['supplier_invoice_no']))} "
        f"| <strong>Snapshot integrity:</strong> {html.escape(report['snapshot_integrity'])} "
        f"| <strong>Rule set:</strong> {html.escape(str(report['rule_set_version']))}</p>"
        f"<p><strong>Totals ({html.escape(report['currency'])}):</strong> "
        f"Invoiced {report['totals']['invoiced']} | Supported {report['totals']['supported']} | "
        f"Unverified {report['totals']['unverified']} | Variance {report['totals']['quantified_variance']} | "
        f"Approved {report['totals']['approved']}</p>"
        "<table><thead><tr><th>Reference</th><th>Evidence Status</th><th>Invoiced</th><th>Supported</th><th>Unverified</th><th>Variance</th><th>Approved</th></tr></thead>"
        f"<tbody>{rows_html}</tbody></table>"
        f"<p style='margin-top:1.5rem;font-size:12px;color:#4f5a47'>{html.escape(report['non_authorisation_statement'])}</p>"
        "</body></html>"
    )
    return Response(
        doc,
        media_type="text/html; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="decision-history-{run.id}.html"'
        },
    )


# ============================================================
# 2. WHAT CHANGED COMPARISON
# ============================================================


@router.get("/assessments/compare")
def compare_assessments(
    previous_run_id: str = Query(...),
    current_run_id: str = Query(...),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prev_run = entity_scope(db, user, db.get(ReconciliationRun, previous_run_id))
    curr_run = entity_scope(db, user, db.get(ReconciliationRun, current_run_id))
    if prev_run.org_id != curr_run.org_id or prev_run.site_id != curr_run.site_id:
        raise HTTPException(
            422, "Cannot compare runs across different organisations or sites"
        )
    prev = _build_decision_reconstruction(db, prev_run)
    curr = _build_decision_reconstruction(db, curr_run)
    if prev["currency"] != curr["currency"]:
        raise HTTPException(422, "Cannot compare runs in different currencies")
    currency = curr["currency"]
    prev_lines = {line["invoice_line_id"]: line for line in prev["lines"]}
    curr_lines = {line["invoice_line_id"]: line for line in curr["lines"]}
    all_ids = sorted(set(prev_lines) | set(curr_lines))
    diffs = []
    changed_count = 0
    unchanged_count = 0
    approval_changed_count = 0
    for lid in all_ids:
        pl = prev_lines.get(lid)
        cl = curr_lines.get(lid)
        p_inv = _dec(pl["invoiced_amount"]) if pl else ZERO
        c_inv = _dec(cl["invoiced_amount"]) if cl else ZERO
        p_sup = _dec(pl["supported_amount"]) if pl else ZERO
        c_sup = _dec(cl["supported_amount"]) if cl else ZERO
        p_unv = _dec(pl["unverified_amount"]) if pl else ZERO
        c_unv = _dec(cl["unverified_amount"]) if cl else ZERO
        p_var = _dec(pl["quantified_variance"]) if pl else ZERO
        c_var = _dec(cl["quantified_variance"]) if cl else ZERO
        p_app = _dec(pl["approved_amount"]) if pl else ZERO
        c_app = _dec(cl["approved_amount"]) if cl else ZERO

        p_ev_ids = {e["id"] for e in (pl["evidence_snapshot"] if pl else [])}
        c_ev_ids = {e["id"] for e in (cl["evidence_snapshot"] if cl else [])}
        added_ev = sorted(c_ev_ids - p_ev_ids)
        removed_ev = sorted(p_ev_ids - c_ev_ids)

        p_rules = {f["rule_code"] for f in (pl["findings"] if pl else [])}
        c_rules = {f["rule_code"] for f in (cl["findings"] if cl else [])}
        resolved_rules = sorted(p_rules - c_rules)
        new_rules = sorted(c_rules - p_rules)
        remaining_rules = sorted(p_rules & c_rules)

        p_cv = (pl or {}).get("contract_snapshot") or {}
        c_cv = (cl or {}).get("contract_snapshot") or {}
        contract_changed = p_cv.get("id") != c_cv.get("id")
        qty_changed = (pl or {}).get("quantity") != (cl or {}).get("quantity")
        rate_changed = (pl or {}).get("unit_price") != (cl or {}).get("unit_price")
        financially_changed = any(
            (p_inv != c_inv, p_sup != c_sup, p_unv != c_unv, p_var != c_var)
        )
        approval_changed = p_app != c_app
        if approval_changed:
            approval_changed_count += 1
        causes = []
        if added_ev:
            causes.append("evidence_added")
        if removed_ev:
            causes.append("evidence_removed")
        if contract_changed:
            causes.append("contract_version_changed")
        if qty_changed:
            causes.append("invoice_quantity_changed")
        if rate_changed:
            causes.append("invoice_rate_changed")

        if not financially_changed:
            unchanged_count += 1
            explanation = "No financial change between assessments."
            ambiguous = False
        elif len(causes) == 1 and causes[0] == "evidence_added":
            ev_obj = next(
                (e for e in cl["evidence_snapshot"] if e["id"] in added_ev), None
            )
            unit = cl.get("unit") or "unit"
            rate_str = _q(
                c_cv.get("rates", [{}])[0].get("rate")
                if c_cv.get("rates")
                else cl.get("unit_price"),
                currency,
            )
            qty_str = cl.get("allocated_quantity") or (
                ev_obj.get("quantity") if ev_obj else "0"
            )
            explanation = f"Additional independently attested evidence supplied ({qty_str} {unit} at {currency} {rate_str}/{unit})."
            ambiguous = False
        elif len(causes) > 1:
            explanation = f"Multiple simultaneous changes ({', '.join(causes)}); manual review required for causal attribution."
            ambiguous = True
        elif not causes:
            explanation = "Financial movement occurred with no single detected input change (unexplained change)."
            ambiguous = True
        else:
            explanation = f"Driven by {causes[0].replace('_', ' ')}."
            ambiguous = False

        if financially_changed:
            changed_count += 1
        diffs.append(
            {
                "invoice_line_id": lid,
                "work_reference": (cl or pl or {}).get("work_reference"),
                "work_code": (cl or pl or {}).get("work_code"),
                "unit": (cl or pl or {}).get("unit"),
                "financially_changed": financially_changed,
                "approval_changed": approval_changed,
                "previous": {
                    "invoiced": _q(p_inv, currency),
                    "supported": _q(p_sup, currency),
                    "unverified": _q(p_unv, currency),
                    "variance": _q(p_var, currency),
                    "approved": _q(p_app, currency),
                    "evidence_status": pl["evidence_status"] if pl else None,
                },
                "current": {
                    "invoiced": _q(c_inv, currency),
                    "supported": _q(c_sup, currency),
                    "unverified": _q(c_unv, currency),
                    "variance": _q(c_var, currency),
                    "approved": _q(c_app, currency),
                    "evidence_status": cl["evidence_status"] if cl else None,
                },
                "delta": {
                    "invoiced": _q(c_inv - p_inv, currency),
                    "supported": _q(c_sup - p_sup, currency),
                    "unverified": _q(c_unv - p_unv, currency),
                    "variance": _q(c_var - p_var, currency),
                    "approved": _q(c_app - p_app, currency),
                },
                "added_evidence_ids": added_ev,
                "removed_evidence_ids": removed_ev,
                "contract_changed": contract_changed,
                "quantity_changed": qty_changed,
                "rate_changed": rate_changed,
                "resolved_findings": resolved_rules,
                "new_findings": new_rules,
                "remaining_findings": remaining_rules,
                "attribution_ambiguous": ambiguous,
                "explanation": explanation,
            }
        )
    summary_delta = {
        key: _q(_dec(curr["totals"][key]) - _dec(prev["totals"][key]), currency)
        for key in (
            "invoiced",
            "supported",
            "unverified",
            "quantified_variance",
            "approved",
        )
    }
    return {
        "previous_run_id": prev_run.id,
        "current_run_id": curr_run.id,
        "currency": currency,
        "previous_totals": prev["totals"],
        "current_totals": curr["totals"],
        "delta_totals": summary_delta,
        "changed_lines_count": changed_count,
        "unchanged_lines_count": unchanged_count,
        "approval_changed_lines_count": approval_changed_count,
        "lines": diffs,
    }


# ============================================================
# 3. EXECUTIVE EXPENDITURE ASSURANCE DASHBOARD
# ============================================================


@router.get("/assurance/executive-dashboard")
def executive_dashboard(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    now = datetime.now(UTC)
    invoices = db.query(Invoice).filter_by(org_id=org_id, site_id=site_id).all()
    contractors = {
        c.id: c.name for c in db.query(Contractor).filter_by(org_id=org_id).all()
    }
    contracts = {
        c.id: c.title
        for c in db.query(Contract).filter_by(org_id=org_id, site_id=site_id).all()
    }
    by_currency: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: defaultdict(Decimal)
    )
    by_contractor: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: defaultdict(Decimal)
    )
    by_work_type: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: defaultdict(Decimal)
    )
    by_contract: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: defaultdict(Decimal)
    )
    monthly: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    ageing = {"0_7d": 0, "8_30d": 0, "31_60d": 0, "60_plus_d": 0}
    recurring: dict[str, int] = defaultdict(int)
    attention: list[dict] = []
    approvals_awaiting = 0
    total_lines = 0
    verified_lines = 0
    unassessed_lines = 0

    for inv in invoices:
        cur = inv.currency
        run = (
            db.query(ReconciliationRun)
            .filter_by(invoice_id=inv.id, is_current=True)
            .first()
        )
        lines = db.query(InvoiceLine).filter_by(invoice_id=inv.id).all()
        line_map = {l.id: l for l in lines}
        total_lines += len(lines)
        if not run:
            unassessed_lines += len(lines)
            inv_sum = sum((_dec(l.amount) for l in lines), ZERO)
            by_currency[cur]["invoiced"] += inv_sum
            by_currency[cur]["unverified"] += inv_sum
            by_currency[cur]["outstanding_evidence_value"] += inv_sum
            continue
        results = db.query(ReconciliationLineResult).filter_by(run_id=run.id).all()
        approvals = {
            a.invoice_line_id: a
            for a in db.query(Approval)
            .filter_by(run_id=run.id)
            .order_by(Approval.created_at)
            .all()
        }
        findings = db.query(Finding).filter_by(run_id=run.id).all()
        findings_by_line: dict[str, list[Finding]] = defaultdict(list)
        for f in findings:
            findings_by_line[f.invoice_line_id].append(f)
            recurring[f.rule_code] += 1
        month_key = (
            f"{(run.completed_at or run.started_at or now).strftime('%Y-%m')}|{cur}"
        )
        for res in results:
            line = line_map.get(res.invoice_line_id)
            inv_amt = _dec(res.invoiced_amount)
            sup_amt = _dec(res.supported_amount)
            unv_amt = _dec(res.unverified_amount)
            var_amt = _dec(res.quantified_variance)
            app = approvals.get(res.invoice_line_id)
            app_amt = _dec(app.amount) if app and app.decision == "approved" else ZERO
            if sup_amt > ZERO and unv_amt == ZERO:
                verified_lines += 1
            if not app and sup_amt > ZERO:
                approvals_awaiting += 1
            for bucket, key in (
                (by_currency[cur], cur),
                (
                    by_contractor[
                        f"{contractors.get(inv.contractor_id, 'Unknown')}|{cur}"
                    ],
                    cur,
                ),
                (
                    by_work_type[
                        f"{resolve_line_description(line.description if line else None, work_code=line.work_code if line else None, contract_title=contracts.get(inv.contract_id))}|{cur}"
                    ],
                    cur,
                ),
                (
                    by_contract[f"{contracts.get(inv.contract_id, 'Unknown')}|{cur}"],
                    cur,
                ),
            ):
                bucket["invoiced"] += inv_amt
                bucket["supported"] += sup_amt
                bucket["unverified"] += unv_amt
                bucket["quantified_variance"] += var_amt
                bucket["approved"] += app_amt
            if not app:
                by_currency[cur]["pending_approval"] += sup_amt
            if unv_amt > ZERO:
                by_currency[cur]["outstanding_evidence_value"] += unv_amt
            monthly[month_key]["invoiced"] += inv_amt
            monthly[month_key]["supported"] += sup_amt
            monthly[month_key]["unverified"] += unv_amt
            monthly[month_key]["quantified_variance"] += var_amt
            line_findings = findings_by_line.get(res.invoice_line_id, [])
            if unv_amt > ZERO or var_amt > ZERO or line_findings:
                age_days = max(
                    0, (now - utc(run.completed_at or run.started_at or now)).days
                )
                if age_days <= 7:
                    ageing["0_7d"] += 1
                elif age_days <= 30:
                    ageing["8_30d"] += 1
                elif age_days <= 60:
                    ageing["31_60d"] += 1
                else:
                    ageing["60_plus_d"] += 1
                materiality = float(unv_amt + var_amt)
                score = round(
                    materiality / 100.0
                    + (30 if unv_amt > ZERO else 0)
                    + (25 if var_amt > ZERO else 0)
                    + min(age_days, 60) * 0.5,
                    1,
                )
                attention.append(
                    {
                        "invoice_id": inv.id,
                        "supplier_invoice_no": inv.supplier_invoice_no,
                        "invoice_line_id": res.invoice_line_id,
                        "work_reference": line.work_reference if line else None,
                        "currency": cur,
                        "unverified_amount": _q(unv_amt, cur),
                        "quantified_variance": _q(var_amt, cur),
                        "findings": sorted({f.rule_code for f in line_findings}),
                        "age_days": age_days,
                        "priority_score": score,
                        "criteria": [
                            c
                            for c, flag in (
                                ("evidence_gap", unv_amt > ZERO),
                                ("contract_deviation", var_amt > ZERO),
                                ("ageing", age_days > 14),
                                ("repeated_exception", len(line_findings) > 1),
                            )
                            if flag
                        ],
                    }
                )

    disputes = db.query(Dispute).filter_by(org_id=org_id, site_id=site_id).all()
    for d in disputes:
        if d.status in OPEN_DISPUTE_STATUSES:
            by_currency[d.currency]["disputed"] += _dec(d.amount)

    reversals = (
        db.query(Reversal)
        .filter_by(org_id=org_id, site_id=site_id, status="approved")
        .all()
    )
    for rev in reversals:
        by_currency[rev.currency]["reversed"] += _dec(rev.amount)

    confirmed_values = (
        db.query(ValueOutcome)
        .filter_by(org_id=org_id, site_id=site_id, status="confirmed")
        .all()
    )
    for vo in confirmed_values:
        if vo.category in ("confirmed_recovery", "credit_note"):
            by_currency[vo.currency]["confirmed_recoveries"] += _dec(vo.amount)
        elif vo.category == "confirmed_avoided_overpayment":
            by_currency[vo.currency]["confirmed_avoided"] += _dec(vo.amount)

    def _fmt_group(
        mapping: dict[str, dict[str, Decimal]], sep_currency: bool = True
    ) -> list[dict]:
        rows = []
        for label, vals in sorted(mapping.items()):
            name, cur = (
                label.split("|", 1) if sep_currency and "|" in label else (label, "USD")
            )
            inv_v = vals.get("invoiced", ZERO)
            sup_v = vals.get("supported", ZERO)
            rows.append(
                {
                    "label": name,
                    "currency": cur,
                    "invoiced": _q(inv_v, cur),
                    "supported": _q(sup_v, cur),
                    "unverified": _q(vals.get("unverified", ZERO), cur),
                    "quantified_variance": _q(
                        vals.get("quantified_variance", ZERO), cur
                    ),
                    "approved": _q(vals.get("approved", ZERO), cur),
                    "substantiation_pct": round(float(sup_v / inv_v * 100), 1)
                    if inv_v > ZERO
                    else 0.0,
                }
            )
        return rows

    currency_totals = {}
    for cur, vals in by_currency.items():
        currency_totals[cur] = {
            key: _q(vals.get(key, ZERO), cur)
            for key in (
                "invoiced",
                "supported",
                "unverified",
                "quantified_variance",
                "approved",
                "pending_approval",
                "disputed",
                "reversed",
                "confirmed_recoveries",
                "confirmed_avoided",
                "outstanding_evidence_value",
            )
        }

    attention.sort(key=lambda x: (-x["priority_score"], x["supplier_invoice_no"]))
    return {
        "generated_at": now.isoformat(),
        "totals_by_currency": currency_totals,
        "coverage": {
            "total_lines": total_lines,
            "verified_lines": verified_lines,
            "unassessed_lines": unassessed_lines,
            "completeness_pct": round((verified_lines / total_lines * 100), 1)
            if total_lines
            else 0.0,
            "approvals_awaiting_action": approvals_awaiting,
            "open_disputes": sum(
                1 for d in disputes if d.status in OPEN_DISPUTE_STATUSES
            ),
        },
        "exposure_by_contractor": _fmt_group(by_contractor),
        "exposure_by_work_type": _fmt_group(by_work_type),
        "exposure_by_contract": _fmt_group(by_contract),
        "monthly_movement": _fmt_group(monthly),
        "exception_ageing": ageing,
        "recurring_discrepancies": dict(sorted(recurring.items(), key=lambda x: -x[1])),
        "what_requires_attention": attention[:20],
        "methodology_note": (
            "Unverified amounts and potential discrepancies are NEVER classified as savings or confirmed loss. "
            "Confirmed recoveries and avoided expenditure count only finance-confirmed value outcome records."
        ),
    }


# ============================================================
# 4. CONTRACTOR PERFORMANCE INTELLIGENCE
# ============================================================


@router.get("/intelligence/contractors")
def contractor_performance(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    contractors = db.query(Contractor).filter_by(org_id=org_id).all()
    disputes_all = db.query(Dispute).filter_by(org_id=org_id, site_id=site_id).all()
    rows = []
    for c in contractors:
        invs = (
            db.query(Invoice)
            .filter_by(org_id=org_id, site_id=site_id, contractor_id=c.id)
            .all()
        )
        if not invs:
            continue
        inv_amt = ZERO
        sup_amt = ZERO
        unv_amt = ZERO
        var_amt = ZERO
        line_count = 0
        supported_lines = 0
        exc_counts: dict[str, int] = defaultdict(int)
        currencies = {i.currency for i in invs}
        currency = next(iter(currencies)) if len(currencies) == 1 else "USD"
        for inv in invs:
            run = (
                db.query(ReconciliationRun)
                .filter_by(invoice_id=inv.id, is_current=True)
                .first()
            )
            if not run:
                continue
            for res in (
                db.query(ReconciliationLineResult).filter_by(run_id=run.id).all()
            ):
                line_count += 1
                inv_amt += _dec(res.invoiced_amount)
                sup_amt += _dec(res.supported_amount)
                unv_amt += _dec(res.unverified_amount)
                var_amt += _dec(res.quantified_variance)
                if (
                    _dec(res.unverified_amount) == ZERO
                    and _dec(res.quantified_variance) == ZERO
                ):
                    supported_lines += 1
            for f in db.query(Finding).filter_by(run_id=run.id).all():
                exc_counts[f.rule_code] += 1
        c_disputes = [
            d
            for d in disputes_all
            if d.counterparty and c.name.lower() in d.counterparty.lower()
        ]
        rows.append(
            {
                "contractor_id": c.id,
                "contractor_name": c.name,
                "currency": currency,
                "status_label": (
                    "Evidence incomplete"
                    if unv_amt > ZERO
                    else "Contractual difference"
                    if var_amt > ZERO
                    else "Repeated exception"
                    if sum(exc_counts.values()) >= 3
                    else "Reviewed"
                ),
                "invoice_count": len(invs),
                "line_count": line_count,
                "submitted_amount": _q(inv_amt, currency),
                "supported_amount": _q(sup_amt, currency),
                "unverified_amount": _q(unv_amt, currency),
                "contractual_difference_amount": _q(var_amt, currency),
                "evidence_completeness_pct": round(
                    float((inv_amt - unv_amt) / inv_amt * 100), 1
                )
                if inv_amt > ZERO
                else 0.0,
                "invoice_accuracy_pct": round(supported_lines / line_count * 100, 1)
                if line_count
                else 0.0,
                "rate_deviations": exc_counts.get("R001", 0),
                "quantity_differences": exc_counts.get("R002", 0),
                "duplicate_flags": exc_counts.get("R003", 0),
                "missing_documentation": exc_counts.get("R007", 0),
                "total_exceptions": sum(exc_counts.values()),
                "dispute_count": len(c_disputes),
                "limitations": (
                    "Computed over current trusted reconciliation runs only; denominators exclude unassessed lines. "
                    "Automated findings indicate review items and never establish fault or dishonesty."
                ),
            }
        )
    return rows


# ============================================================
# 5. EXPLORATION PROGRAMME COST TRACEABILITY
# ============================================================


class ProjectIn(Scoped):
    code: Text
    name: Text
    external_id: Text | None = None
    source_system: Text | None = None
    budget_amount: Decimal | None = Field(default=None, ge=0)
    currency: str = "USD"


class ProgrammeIn(Scoped):
    project_id: Text | None = None
    code: Text
    name: Text
    tenement: Text | None = None
    external_id: Text | None = None
    source_system: Text | None = None
    budget_amount: Decimal | None = Field(default=None, ge=0)
    currency: str = "USD"


class TargetIn(Scoped):
    programme_id: Text
    code: Text
    name: Text
    external_id: Text | None = None


class DrillholeIn(Scoped):
    programme_id: Text
    target_id: Text | None = None
    hole_id: Text
    external_id: Text | None = None
    source_system: Text | None = None
    planned_depth_m: Decimal | None = Field(default=None, ge=0)
    recorded_max_depth_m: Decimal | None = Field(default=None, ge=0)
    actual_drilled_m: Decimal | None = Field(default=None, ge=0)
    redrilled_m: Decimal | None = Field(default=None, ge=0)
    billable_m: Decimal | None = Field(default=None, ge=0)
    accepted_m: Decimal | None = Field(default=None, ge=0)
    status: Literal["planned", "drilling", "completed", "suspended", "abandoned"] = (
        "planned"
    )
    notes: str | None = Field(default=None, max_length=2000)


@router.post("/exploration/projects")
def create_project(
    body: ProjectIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    scope(
        db,
        user,
        body.org_id,
        body.site_id,
        "tenant_admin",
        "contract_preparer",
        "contract_approver",
    )
    cur = normalize_currency(body.currency)
    row = Project(
        org_id=body.org_id,
        site_id=body.site_id,
        code=body.code,
        name=body.name,
        external_id=body.external_id,
        source_system=body.source_system,
        budget_amount=body.budget_amount,
        currency=cur,
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    audit(db, user, row, "project.created", {"code": row.code})
    out = fields(
        row,
        "id",
        "org_id",
        "site_id",
        "code",
        "name",
        "external_id",
        "source_system",
        "budget_amount",
        "currency",
        "status",
    )
    db.commit()
    return out


@router.get("/exploration/projects")
def list_projects(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    return [
        fields(
            r,
            "id",
            "code",
            "name",
            "external_id",
            "source_system",
            "budget_amount",
            "currency",
            "status",
        )
        for r in db.query(Project)
        .filter_by(org_id=org_id)
        .order_by(Project.created_at.desc())
        .limit(100)
    ]


@router.post("/exploration/programmes")
def create_programme(
    body: ProgrammeIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    scope(
        db,
        user,
        body.org_id,
        body.site_id,
        "tenant_admin",
        "contract_preparer",
        "contract_approver",
    )
    cur = normalize_currency(body.currency)
    row = ExplorationProgramme(
        org_id=body.org_id,
        site_id=body.site_id,
        project_id=body.project_id,
        code=body.code,
        name=body.name,
        tenement=body.tenement,
        external_id=body.external_id,
        source_system=body.source_system,
        budget_amount=body.budget_amount,
        currency=cur,
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    audit(db, user, row, "programme.created", {"code": row.code})
    out = fields(
        row,
        "id",
        "project_id",
        "code",
        "name",
        "tenement",
        "external_id",
        "source_system",
        "budget_amount",
        "currency",
        "status",
    )
    db.commit()
    return out


@router.get("/exploration/programmes")
def list_programmes(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    return [
        fields(
            r,
            "id",
            "project_id",
            "code",
            "name",
            "tenement",
            "external_id",
            "source_system",
            "budget_amount",
            "currency",
            "status",
        )
        for r in db.query(ExplorationProgramme)
        .filter_by(org_id=org_id, site_id=site_id)
        .order_by(ExplorationProgramme.created_at.desc())
        .limit(100)
    ]


@router.post("/exploration/targets")
def create_target(
    body: TargetIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    scope(
        db,
        user,
        body.org_id,
        body.site_id,
        "tenant_admin",
        "contract_preparer",
        "operations_verifier",
    )
    prog = db.get(ExplorationProgramme, body.programme_id)
    if not prog or prog.org_id != body.org_id or prog.site_id != body.site_id:
        raise HTTPException(404, "Exploration programme not found")
    row = GeologicalTarget(
        org_id=body.org_id,
        site_id=body.site_id,
        programme_id=prog.id,
        code=body.code,
        name=body.name,
        external_id=body.external_id,
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    out = fields(row, "id", "programme_id", "code", "name", "external_id")
    db.commit()
    return out


@router.post("/exploration/drillholes")
def create_drillhole(
    body: DrillholeIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    scope(
        db,
        user,
        body.org_id,
        body.site_id,
        "tenant_admin",
        "contract_preparer",
        "operations_verifier",
    )
    prog = db.get(ExplorationProgramme, body.programme_id)
    if not prog or prog.org_id != body.org_id or prog.site_id != body.site_id:
        raise HTTPException(404, "Exploration programme not found")
    row = Drillhole(
        org_id=body.org_id,
        site_id=body.site_id,
        programme_id=prog.id,
        target_id=body.target_id,
        hole_id=body.hole_id,
        external_id=body.external_id,
        source_system=body.source_system,
        planned_depth_m=body.planned_depth_m,
        recorded_max_depth_m=body.recorded_max_depth_m,
        actual_drilled_m=body.actual_drilled_m,
        redrilled_m=body.redrilled_m,
        billable_m=body.billable_m,
        accepted_m=body.accepted_m,
        status=body.status,
        notes=body.notes,
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    audit(db, user, row, "drillhole.registered", {"hole_id": row.hole_id})
    out = fields(
        row,
        "id",
        "programme_id",
        "target_id",
        "hole_id",
        "external_id",
        "source_system",
        "planned_depth_m",
        "recorded_max_depth_m",
        "actual_drilled_m",
        "redrilled_m",
        "billable_m",
        "accepted_m",
        "status",
    )
    db.commit()
    return out


@router.get("/exploration/summary")
def exploration_summary(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    programmes = (
        db.query(ExplorationProgramme).filter_by(org_id=org_id, site_id=site_id).all()
    )
    holes = db.query(Drillhole).filter_by(org_id=org_id, site_id=site_id).all()
    targets = {
        t.id: t.name
        for t in db.query(GeologicalTarget)
        .filter_by(org_id=org_id, site_id=site_id)
        .all()
    }
    lines = (
        db.query(InvoiceLine)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .filter(Invoice.org_id == org_id, Invoice.site_id == site_id)
        .all()
    )
    spend_by_hole: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: defaultdict(Decimal)
    )
    spend_by_prog: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: defaultdict(Decimal)
    )
    for line in lines:
        res = (
            db.query(ReconciliationLineResult)
            .join(
                ReconciliationRun,
                ReconciliationRun.id == ReconciliationLineResult.run_id,
            )
            .filter(
                ReconciliationRun.is_current.is_(True),
                ReconciliationLineResult.invoice_line_id == line.id,
            )
            .first()
        )
        sup = _dec(res.supported_amount) if res else ZERO
        unv = _dec(res.unverified_amount) if res else _dec(line.amount)
        var = _dec(res.quantified_variance) if res else ZERO
        if line.drillhole_id:
            spend_by_hole[line.drillhole_id]["claimed_m"] += _dec(line.quantity)
            spend_by_hole[line.drillhole_id]["supported"] += sup
            spend_by_hole[line.drillhole_id]["unverified"] += unv
            spend_by_hole[line.drillhole_id]["variance"] += var
        if line.programme_id:
            spend_by_prog[line.programme_id]["claimed_m"] += _dec(line.quantity)
            spend_by_prog[line.programme_id]["supported"] += sup
            spend_by_prog[line.programme_id]["unverified"] += unv
            spend_by_prog[line.programme_id]["variance"] += var

    hole_rows = []
    for h in holes:
        st = spend_by_hole[h.id]
        drilled = _dec(h.actual_drilled_m or h.recorded_max_depth_m)
        sup_cost = st["supported"]
        hole_rows.append(
            {
                **fields(
                    h,
                    "id",
                    "programme_id",
                    "hole_id",
                    "external_id",
                    "planned_depth_m",
                    "recorded_max_depth_m",
                    "actual_drilled_m",
                    "redrilled_m",
                    "billable_m",
                    "accepted_m",
                    "status",
                ),
                "target_name": targets.get(h.target_id) if h.target_id else None,
                "claimed_m": str(st["claimed_m"]),
                "supported_amount": _q(sup_cost),
                "unverified_amount": _q(st["unverified"]),
                "variance_amount": _q(st["variance"]),
                "supported_cost_per_metre": _q(sup_cost / drilled)
                if drilled > ZERO and sup_cost > ZERO
                else None,
            }
        )
    prog_rows = []
    for p in programmes:
        st = spend_by_prog[p.id]
        budget = _dec(p.budget_amount) if p.budget_amount is not None else None
        p_holes = [h for h in holes if h.programme_id == p.id]
        accepted_m = sum((_dec(h.accepted_m) for h in p_holes), ZERO)
        prog_rows.append(
            {
                **fields(
                    p,
                    "id",
                    "code",
                    "name",
                    "tenement",
                    "external_id",
                    "currency",
                    "status",
                ),
                "drillhole_count": len(p_holes),
                "recorded_max_depth_total_m": str(
                    sum((_dec(h.recorded_max_depth_m) for h in p_holes), ZERO)
                ),
                "accepted_m_total": str(accepted_m),
                "claimed_m": str(st["claimed_m"]),
                "budget_amount": _q(budget, p.currency) if budget is not None else None,
                "supported_amount": _q(st["supported"], p.currency),
                "outstanding_exposure": _q(
                    st["unverified"] + st["variance"], p.currency
                ),
                "remaining_budget": _q(budget - st["supported"], p.currency)
                if budget is not None
                else None,
                "supported_cost_per_metre": _q(st["supported"] / accepted_m, p.currency)
                if accepted_m > ZERO
                else None,
            }
        )
    return {
        "programmes": prog_rows,
        "drillholes": hole_rows,
        "caveat": (
            "Public geological drillhole depth is never automatically equated with contractor financial entitlement. "
            "Supported amounts come strictly from attested operational evidence and approved contracts."
        ),
    }


# ============================================================
# 6. EVIDENCE-BASED WHAT-IF SCENARIO ANALYSIS
# ============================================================


class ScenarioOverrideIn(StrictModel):
    invoice_line_id: Text
    additional_verified_qty: Decimal = Decimal(0)
    override_unit_price: Decimal | None = None
    override_contract_rate: Decimal | None = None
    withdraw_evidence: bool = False
    accept_dispute: bool = False
    variation_rate_delta: Decimal = Decimal(0)


class ScenarioIn(Scoped):
    run_id: Text
    name: Text = "What-if scenario"
    overrides: list[ScenarioOverrideIn] = Field(default_factory=list, max_length=200)


@router.post("/scenarios/simulate")
def simulate_scenario(
    body: ScenarioIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    run = entity_scope(db, user, db.get(ReconciliationRun, body.run_id))
    if run.org_id != body.org_id or run.site_id != body.site_id:
        raise HTTPException(404, "Run not found in selected scope")
    actual = _build_decision_reconstruction(db, run)
    currency = actual["currency"]
    override_map = {o.invoice_line_id: o for o in body.overrides}
    sim_totals = {
        "invoiced": ZERO,
        "supported": ZERO,
        "unverified": ZERO,
        "variance": ZERO,
    }
    sim_lines = []
    for line in actual["lines"]:
        ov = override_map.get(line["invoice_line_id"])
        qty = _dec(line.get("quantity"))
        rate = _dec(
            ov.override_unit_price
            if ov and ov.override_unit_price is not None
            else line.get("unit_price")
        )
        verified_qty = _dec(line.get("allocated_quantity"))
        refs = [e["id"] for e in line.get("evidence_snapshot", [])]
        if ov:
            if ov.withdraw_evidence:
                verified_qty = ZERO
                refs = []
            elif ov.additional_verified_qty != ZERO:
                verified_qty = max(ZERO, verified_qty + ov.additional_verified_qty)
                if verified_qty > ZERO and not refs:
                    refs = ["SIMULATED-EVIDENCE"]
        cv_snap = line.get("contract_snapshot")
        cv = None
        if cv_snap:
            rates = []
            for rl in cv_snap.get("rates", []):
                r_copy = dict(rl)
                if ov and ov.override_contract_rate is not None:
                    r_copy["rate"] = str(ov.override_contract_rate)
                elif ov and ov.variation_rate_delta != ZERO:
                    r_copy["rate"] = str(
                        _dec(r_copy.get("rate")) + ov.variation_rate_delta
                    )
                rates.append(r_copy)
            cv = ContractVersionInput(
                id=cv_snap["id"],
                status="approved",
                effective_from=_dt(cv_snap["effective_from"]),
                effective_to=_dt(cv_snap["effective_to"])
                if cv_snap.get("effective_to") and cv_snap["effective_to"] != "None"
                else None,
                currency=cv_snap["currency"],
                rate_lines=rates,
                lifecycle_status=cv_snap.get("lifecycle_status"),
                tax_treatment=cv_snap.get("tax_treatment") or "none",
                tax_rate_percent=_dec(cv_snap.get("tax_rate_percent")),
            )
        res = reconcile_line(
            InvoiceLineInput(
                line_id=line["invoice_line_id"],
                quantity=qty,
                unit=line.get("unit") or "hour",
                unit_price=rate,
                service_date=_dt(line["service_date"])
                if line.get("service_date")
                else None,
                work_code=line.get("work_code"),
                work_reference=line.get("work_reference"),
            ),
            cv,
            verified_qty,
            refs,
        )
        sup_amt = res.supported_amount
        unv_amt = res.unverified_amount
        var_amt = res.quantified_variance
        if ov and ov.accept_dispute and var_amt > ZERO:
            sup_amt = res.invoiced_amount
            var_amt = ZERO
        sim_totals["invoiced"] += res.invoiced_amount
        sim_totals["supported"] += sup_amt
        sim_totals["unverified"] += unv_amt
        sim_totals["variance"] += var_amt
        sim_lines.append(
            {
                "invoice_line_id": line["invoice_line_id"],
                "work_reference": line.get("work_reference"),
                "actual_supported": line["supported_amount"],
                "simulated_supported": _q(sup_amt, currency),
                "actual_unverified": line["unverified_amount"],
                "simulated_unverified": _q(unv_amt, currency),
                "actual_variance": line["quantified_variance"],
                "simulated_variance": _q(var_amt, currency),
                "evidence_status": res.evidence_status,
                "modified": ov is not None,
            }
        )
    return {
        "watermark": SCENARIO_WATERMARK,
        "mutates_records": False,
        "scenario_name": body.name,
        "run_id": run.id,
        "currency": currency,
        "actual_totals": actual["totals"],
        "simulated_totals": {k: _q(v, currency) for k, v in sim_totals.items()},
        "delta": {
            "supported": _q(
                sim_totals["supported"] - _dec(actual["totals"]["supported"]), currency
            ),
            "unverified": _q(
                sim_totals["unverified"] - _dec(actual["totals"]["unverified"]),
                currency,
            ),
            "variance": _q(
                sim_totals["variance"] - _dec(actual["totals"]["quantified_variance"]),
                currency,
            ),
        },
        "lines": sim_lines,
    }


# ============================================================
# 7. COMMERCIAL VALUE & VERIFIED ROI
# ============================================================


class ValueOutcomeIn(Scoped):
    category: Literal[
        "confirmed_recovery",
        "confirmed_avoided_overpayment",
        "credit_note",
        "admin_savings",
        "implementation_cost",
        "subscription_cost",
        "review_time",
    ]
    amount: Decimal = Field(ge=0)
    currency: str = "USD"
    invoice_line_id: Text | None = None
    run_id: Text | None = None
    dispute_id: Text | None = None
    reversal_id: Text | None = None
    reference_code: Text | None = None
    evidence_notes: str = Field(min_length=5, max_length=4000)
    review_time_minutes: int | None = Field(default=None, ge=0)
    baseline_minutes: int | None = Field(default=None, ge=0)


@router.post("/value-outcomes")
def create_value_outcome(
    body: ValueOutcomeIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    scope(
        db,
        user,
        body.org_id,
        body.site_id,
        "ap_analyst",
        "finance_approver",
        "tenant_admin",
    )
    cur = normalize_currency(body.currency)
    row = ValueOutcome(
        org_id=body.org_id,
        site_id=body.site_id,
        category=body.category,
        amount=body.amount,
        currency=cur,
        invoice_line_id=body.invoice_line_id,
        run_id=body.run_id,
        dispute_id=body.dispute_id,
        reversal_id=body.reversal_id,
        reference_code=body.reference_code,
        evidence_notes=body.evidence_notes,
        review_time_minutes=body.review_time_minutes,
        baseline_minutes=body.baseline_minutes,
        status="recorded",
        recorded_by=user.id,
    )
    db.add(row)
    db.flush()
    audit(
        db,
        user,
        row,
        "value_outcome.recorded",
        {"category": row.category, "amount": str(row.amount)},
    )
    out = fields(
        row,
        "id",
        "category",
        "amount",
        "currency",
        "status",
        "reference_code",
        "evidence_notes",
        "recorded_by",
        "created_at",
    )
    db.commit()
    return out


@router.post("/value-outcomes/{outcome_id}/confirm")
def confirm_value_outcome(
    outcome_id: str, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    row = db.query(ValueOutcome).filter_by(id=outcome_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Value outcome not found")
    scope(db, user, row.org_id, row.site_id, "finance_approver", "tenant_admin")
    if row.recorded_by == user.id:
        raise HTTPException(
            403, "A distinct finance reviewer must confirm a value outcome"
        )
    if row.status == "confirmed":
        raise HTTPException(409, "Value outcome is already confirmed")
    row.status = "confirmed"
    row.confirmed_by = user.id
    row.confirmed_at = datetime.now(UTC)
    audit(
        db,
        user,
        row,
        "value_outcome.confirmed",
        {"category": row.category, "amount": str(row.amount)},
    )
    out = fields(
        row,
        "id",
        "category",
        "amount",
        "currency",
        "status",
        "confirmed_by",
        "confirmed_at",
    )
    db.commit()
    return out


@router.get("/value-outcomes/summary")
def value_outcomes_summary(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    dash = executive_dashboard(org_id, site_id, user, db)
    outcomes = (
        db.query(ValueOutcome)
        .filter_by(org_id=org_id, site_id=site_id)
        .order_by(ValueOutcome.created_at.desc())
        .all()
    )
    confirmed = [o for o in outcomes if o.status == "confirmed"]
    by_cur: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for o in confirmed:
        by_cur[o.currency][o.category] += _dec(o.amount)
    roi = {}
    for cur, vals in by_cur.items():
        recoveries = vals["confirmed_recovery"] + vals["credit_note"]
        avoided = vals["confirmed_avoided_overpayment"]
        admin = vals["admin_savings"]
        costs = vals["implementation_cost"] + vals["subscription_cost"]
        net = recoveries + avoided + admin - costs
        roi[cur] = {
            "confirmed_recoveries": _q(recoveries, cur),
            "confirmed_avoided_expenditure": _q(avoided, cur),
            "verified_admin_savings": _q(admin, cur),
            "costs": _q(costs, cur),
            "verified_net_benefit": _q(net, cur),
        }
    return {
        "dashboard_position": dash["totals_by_currency"],
        "verified_roi_by_currency": roi,
        "outcomes": [
            fields(
                o,
                "id",
                "category",
                "amount",
                "currency",
                "status",
                "reference_code",
                "evidence_notes",
                "recorded_by",
                "confirmed_by",
                "confirmed_at",
            )
            for o in outcomes[:100]
        ],
        "formula": "verified_net_benefit = confirmed_recoveries + confirmed_avoided_expenditure + verified_admin_savings - costs",
        "limitation": "Unverified amounts and potential discrepancies are never included in verified ROI.",
    }


# ============================================================
# 8. INVESTMENT COMMITTEE REPORTS
# ============================================================


class ICReportIn(Scoped):
    title: Text
    project_id: Text | None = None
    currency: str = "USD"
    prior_report_id: Text | None = None
    period_start: datetime | None = None
    period_end: datetime | None = None


@router.post("/ic-reports")
def freeze_ic_report(
    body: ICReportIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    scope(
        db,
        user,
        body.org_id,
        body.site_id,
        "finance_approver",
        "tenant_admin",
        "auditor",
        "contract_approver",
    )
    cur = normalize_currency(body.currency)
    dash = executive_dashboard(body.org_id, body.site_id, user, db)
    contractors = contractor_performance(body.org_id, body.site_id, user, db)
    prior_snapshot = None
    if body.prior_report_id:
        prior = db.get(ICReport, body.prior_report_id)
        if prior and prior.org_id == body.org_id and prior.site_id == body.site_id:
            prior_snapshot = json.loads(prior.snapshot_json)
    snapshot = {
        "title": body.title,
        "org_id": body.org_id,
        "site_id": body.site_id,
        "project_id": body.project_id,
        "currency": cur,
        "generated_at": datetime.now(UTC).isoformat(),
        "generated_by": user.id,
        "period_start": body.period_start.isoformat() if body.period_start else None,
        "period_end": body.period_end.isoformat() if body.period_end else None,
        "executive_summary": f"Financial position frozen for {cur} review across {dash['coverage']['total_lines']} scoped invoice lines.",
        "financial_position": dash["totals_by_currency"].get(cur, {}),
        "prior_position": prior_snapshot.get("financial_position")
        if prior_snapshot
        else None,
        "coverage": dash["coverage"],
        "contractor_exposure": dash["exposure_by_contractor"],
        "contractor_performance": contractors,
        "what_requires_attention": dash["what_requires_attention"],
        "recurring_discrepancies": dash["recurring_discrepancies"],
        "methodology_and_limitations": dash["methodology_note"],
        "recommended_actions": [
            "Obtain independent attestation for all outstanding evidence gaps.",
            "Resolve quantified contractual differences prior to payment release.",
        ],
    }
    raw = json.dumps(snapshot, sort_keys=True, default=str)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    row = ICReport(
        org_id=body.org_id,
        site_id=body.site_id,
        project_id=body.project_id,
        title=body.title,
        period_start=utc(body.period_start) if body.period_start else None,
        period_end=utc(body.period_end) if body.period_end else None,
        currency=cur,
        prior_report_id=body.prior_report_id,
        status="frozen",
        snapshot_json=raw,
        content_hash=digest,
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    audit(db, user, row, "ic_report.frozen", {"content_hash": digest})
    out = {
        **fields(
            row,
            "id",
            "title",
            "currency",
            "status",
            "content_hash",
            "prior_report_id",
            "frozen_at",
        ),
        "snapshot": snapshot,
    }
    db.commit()
    return out


@router.get("/ic-reports")
def list_ic_reports(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    rows = (
        db.query(ICReport)
        .filter_by(org_id=org_id, site_id=site_id)
        .order_by(ICReport.frozen_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            **fields(
                r,
                "id",
                "title",
                "currency",
                "status",
                "content_hash",
                "prior_report_id",
                "frozen_at",
            ),
            "snapshot": json.loads(r.snapshot_json),
        }
        for r in rows
    ]


@router.get("/ic-reports/{report_id}/export")
def export_ic_report(
    report_id: str,
    format: Literal["json", "html"] = "html",
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = entity_scope(db, user, db.get(ICReport, report_id))
    snap = json.loads(row.snapshot_json)
    if format == "json":
        return Response(
            json.dumps(
                {"id": row.id, "content_hash": row.content_hash, "snapshot": snap},
                indent=2,
                sort_keys=True,
            ),
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="ic-report-{row.id}.json"'
            },
        )
    fp = snap.get("financial_position") or {}
    doc = (
        f"<!doctype html><html><head><meta charset='utf-8'><title>{html.escape(row.title)}</title>"
        "<style>body{font-family:system-ui,sans-serif;margin:2rem;color:#1b241c}table{border-collapse:collapse;width:100%;margin:1rem 0}"
        "th,td{border:1px solid #d4dcd0;padding:8px;font-size:13px}th{background:#f3f6f1;text-align:left}</style></head><body>"
        f"<h1>MineAssure — Investment Committee Assurance Pack</h1>"
        f"<h2>{html.escape(row.title)}</h2>"
        f"<p><strong>Report ID:</strong> {html.escape(row.id)} | <strong>Frozen:</strong> {html.escape(str(row.frozen_at))} | <strong>SHA-256:</strong> <code>{html.escape(row.content_hash)}</code></p>"
        "<h3>Financial Position</h3><table><thead><tr><th>Metric</th><th>Amount</th></tr></thead><tbody>"
        + "".join(
            f"<tr><td>{html.escape(k)}</td><td style='text-align:right'>{html.escape(str(v))}</td></tr>"
            for k, v in fp.items()
        )
        + "</tbody></table>"
        f"<h3>Methodology &amp; Limitations</h3><p>{html.escape(str(snap.get('methodology_and_limitations', '')))}</p>"
        "</body></html>"
    )
    return Response(
        doc,
        media_type="text/html; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="ic-report-{row.id}.html"'
        },
    )


# ============================================================
# 9. WORK-TYPE CONFIGS, ENTITLEMENTS, INTEROP, OUTBOX
# ============================================================


class WorkTypeConfigIn(Scoped):
    work_code: Text
    description: Text
    default_unit: str | None = None
    category: str | None = None


@router.get("/work-type-configs")
def list_work_type_configs(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id)
    custom = db.query(WorkTypeConfig).filter_by(org_id=org_id).all()
    return {
        "defaults": WORK_TYPE_CATALOG,
        "overrides": [
            fields(
                c,
                "id",
                "site_id",
                "work_code",
                "description",
                "default_unit",
                "category",
            )
            for c in custom
        ],
    }


@router.post("/work-type-configs")
def upsert_work_type_config(
    body: WorkTypeConfigIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, body.org_id, body.site_id, "tenant_admin", "contract_preparer")
    existing = (
        db.query(WorkTypeConfig)
        .filter_by(org_id=body.org_id, site_id=body.site_id, work_code=body.work_code)
        .first()
    )
    if existing:
        existing.description = body.description
        existing.default_unit = body.default_unit
        existing.category = body.category
        row = existing
    else:
        row = WorkTypeConfig(
            org_id=body.org_id,
            site_id=body.site_id,
            work_code=body.work_code,
            description=body.description,
            default_unit=body.default_unit,
            category=body.category,
            created_by=user.id,
        )
        db.add(row)
    db.flush()
    out = fields(row, "id", "work_code", "description", "default_unit", "category")
    db.commit()
    return out


class EntitlementIn(StrictModel):
    org_id: Text
    max_projects: int | None = Field(default=None, ge=1)
    max_users: int | None = Field(default=None, ge=1)
    max_monthly_transactions: int | None = Field(default=None, ge=1)
    enabled_modules: list[str] = Field(default_factory=lambda: ["core"])
    support_tier: str = "pilot"
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    evaluation_only: bool = True
    read_only_on_expiry: bool = True
    deployment_rights: str = "hosted_demo"
    notes: str | None = Field(default=None, max_length=2000)


@router.get("/entitlements")
def get_entitlements(
    org_id: str, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    scope(db, user, org_id, None, "tenant_admin", "auditor", "finance_approver")
    row = db.query(TenantEntitlement).filter_by(org_id=org_id).first()
    now = datetime.now(UTC)
    expired = bool(row and row.valid_until and utc(row.valid_until) < now)
    return {
        "org_id": org_id,
        "configured": row is not None,
        "max_projects": row.max_projects if row else None,
        "max_users": row.max_users if row else None,
        "max_monthly_transactions": row.max_monthly_transactions if row else None,
        "enabled_modules": json.loads(row.enabled_modules_json) if row else ["core"],
        "support_tier": row.support_tier if row else "pilot",
        "valid_from": row.valid_from.isoformat() if row and row.valid_from else None,
        "valid_until": row.valid_until.isoformat() if row and row.valid_until else None,
        "evaluation_only": row.evaluation_only if row else True,
        "read_only_on_expiry": row.read_only_on_expiry if row else True,
        "deployment_rights": row.deployment_rights if row else "hosted_demo",
        "expired": expired,
        "access_mode": "read_only_export"
        if (expired and (not row or row.read_only_on_expiry))
        else "active",
        "ip_owner": "Nexus Agronomics",
        "data_retention_policy": "Customer historical records are never arbitrarily deleted upon pilot expiry.",
    }


@router.put("/entitlements")
def put_entitlements(
    body: EntitlementIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    scope(db, user, body.org_id, None, "tenant_admin")
    row = db.query(TenantEntitlement).filter_by(org_id=body.org_id).first()
    if row is None:
        row = TenantEntitlement(org_id=body.org_id)
        db.add(row)
    row.max_projects = body.max_projects
    row.max_users = body.max_users
    row.max_monthly_transactions = body.max_monthly_transactions
    row.enabled_modules_json = json.dumps(body.enabled_modules)
    row.support_tier = body.support_tier
    row.valid_from = utc(body.valid_from) if body.valid_from else None
    row.valid_until = utc(body.valid_until) if body.valid_until else None
    row.evaluation_only = body.evaluation_only
    row.read_only_on_expiry = body.read_only_on_expiry
    row.deployment_rights = body.deployment_rights
    row.notes = body.notes
    row.updated_by = user.id
    db.flush()
    audit(
        db,
        user,
        row,
        "entitlements.updated",
        {"support_tier": row.support_tier, "evaluation_only": row.evaluation_only},
    )
    db.commit()
    return get_entitlements(body.org_id, user, db)


class WebhookIn(Scoped):
    name: Text
    target_url: Text
    event_types: list[str] = Field(default_factory=list)


@router.get("/integrations/webhooks")
def list_webhooks(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id, "tenant_admin", "auditor")
    return [
        {
            **fields(w, "id", "name", "target_url", "is_active", "created_at"),
            "event_types": json.loads(w.event_types_json or "[]"),
        }
        for w in db.query(WebhookSubscription).filter_by(org_id=org_id).all()
    ]


@router.post("/integrations/webhooks")
def create_webhook(
    body: WebhookIn, user=Depends(get_current_user), db: Session = Depends(get_db)
):
    scope(db, user, body.org_id, body.site_id, "tenant_admin")
    if not body.target_url.startswith("https://"):
        raise HTTPException(422, "Webhook target URL must use HTTPS")
    row = WebhookSubscription(
        org_id=body.org_id,
        site_id=body.site_id,
        name=body.name,
        target_url=body.target_url,
        event_types_json=json.dumps(body.event_types),
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    audit(db, user, row, "webhook.created", {"name": row.name})
    out = {
        **fields(row, "id", "name", "target_url", "is_active"),
        "event_types": body.event_types,
    }
    db.commit()
    return out


@router.get("/integrations/sandbox-payloads")
def integration_sandbox_payloads():
    """Vendor-neutral synthetic example payloads for exploration interoperability."""
    return {
        "disclaimer": (
            "Synthetic interoperability examples only. MineAssure does not claim an active "
            "integration with any named third-party platform (e.g., LYNAI, Mining Claw, SAP, or AVA)."
        ),
        "examples": {
            "exploration_drillhole": {
                "endpoint": "POST /api/v1/exploration/drillholes",
                "payload": {
                    "org_id": "org-demo",
                    "site_id": "site-1",
                    "programme_id": "<programme-id>",
                    "hole_id": "EXT-DH-001",
                    "external_id": "partner-hole-uuid-001",
                    "source_system": "external-geology-platform",
                    "planned_depth_m": "180.00",
                    "recorded_max_depth_m": "175.00",
                    "status": "completed",
                },
            },
            "idempotent_evidence_ingestion": {
                "endpoint": "POST /api/v1/evidence",
                "headers": {"Idempotency-Key": "ext-platform-ev-2026-0001"},
                "payload": {
                    "org_id": "org-demo",
                    "site_id": "site-1",
                    "contract_id": "<contract-id>",
                    "work_code": "DRILL",
                    "work_reference": "EXT-DH-001",
                    "quantity": "175.00",
                    "unit": "metre",
                    "service_date": "2026-09-15T00:00:00Z",
                    "source_type": "system_derived",
                    "evidence_category": "drill_log",
                    "source_system": "external-geology-platform",
                    "source_record_id": "LOG-0001",
                },
            },
        },
    }


@router.get("/outbox")
def list_outbox(
    org_id: str,
    site_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope(db, user, org_id, site_id, "tenant_admin", "auditor")
    return [
        fields(
            e,
            "id",
            "event_type",
            "entity_type",
            "entity_id",
            "status",
            "attempts",
            "available_at",
            "processed_at",
            "created_at",
        )
        for e in db.query(OutboxEvent)
        .filter_by(org_id=org_id)
        .order_by(OutboxEvent.created_at.desc())
        .limit(100)
    ]


# ============================================================
# 10. SYNTHETIC SA DRILLING BENCHMARK DEMO SEED
# ============================================================


@router.post("/demo/sa-drilling-benchmark/seed")
def seed_sa_drilling_demo(
    body: Scoped,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Seed the clearly labelled synthetic South Australian drilling benchmark.

    Admin-only and idempotent (refuses duplicate creation for the same site
    code). Preserves all unrelated tenants and records.
    """
    scope(db, user, body.org_id, body.site_id, "tenant_admin")
    existing_prog = (
        db.query(ExplorationProgramme)
        .filter_by(org_id=body.org_id, site_id=body.site_id, code="SA-DRILL-BENCH")
        .first()
    )
    if existing_prog:
        inv = (
            db.query(Invoice)
            .filter_by(
                org_id=body.org_id,
                site_id=body.site_id,
                supplier_invoice_no="SA-BENCH-INV-001",
            )
            .first()
        )
        runs = (
            db.query(ReconciliationRun)
            .filter_by(invoice_id=inv.id)
            .order_by(ReconciliationRun.version)
            .all()
            if inv
            else []
        )
        return {
            "status": "already_seeded",
            "programme_id": existing_prog.id,
            "invoice_id": inv.id if inv else None,
            "run_ids": [r.id for r in runs],
            "label": "Synthetic benchmark — not genuine contractor invoices or customer traction.",
        }

    # Find distinct approver / verifier users if present in org; fall back clearly.
    members = db.query(Membership).filter_by(org_id=body.org_id).all()

    def _pick(role: str, exclude: set[str]) -> str:
        for m in members:
            if m.role == role and m.user_id not in exclude:
                return m.user_id
        return user.id

    preparer_id = _pick("contract_preparer", set())
    approver_id = _pick("contract_approver", {preparer_id})
    verifier_id = _pick("operations_verifier", {user.id})
    finance_id = _pick("finance_approver", {preparer_id, approver_id})

    contractor = Contractor(
        org_id=body.org_id, name="Outback Synthetic Drilling Co (Demo)"
    )
    db.add(contractor)
    db.flush()
    project = Project(
        org_id=body.org_id,
        site_id=body.site_id,
        code="SA-BENCH-PROJ",
        name="South Australia Drilling Benchmark (Synthetic)",
        external_id="SYNTH-SA-2026",
        source_system="synthetic-benchmark",
        budget_amount=Decimal("400000.00"),
        currency=CONTRACT_CURRENCY,
        created_by=user.id,
    )
    db.add(project)
    db.flush()
    programme = ExplorationProgramme(
        org_id=body.org_id,
        site_id=body.site_id,
        project_id=project.id,
        code="SA-DRILL-BENCH",
        name="SA 16-Hole RC Benchmark Programme (Synthetic)",
        tenement="EL-SYNTH-2026",
        external_id="SYNTH-PROG-001",
        source_system="synthetic-benchmark",
        budget_amount=Decimal("400000.00"),
        currency=CONTRACT_CURRENCY,
        created_by=user.id,
    )
    db.add(programme)
    db.flush()
    target_map: dict[str, str] = {}
    hole_map: dict[str, str] = {}
    for h in SA_DRILLING_HOLES:
        if h.target not in target_map:
            t = GeologicalTarget(
                org_id=body.org_id,
                site_id=body.site_id,
                programme_id=programme.id,
                code=h.target.upper().replace(" ", "-"),
                name=h.target,
                created_by=user.id,
            )
            db.add(t)
            db.flush()
            target_map[h.target] = t.id
        dh = Drillhole(
            org_id=body.org_id,
            site_id=body.site_id,
            programme_id=programme.id,
            target_id=target_map[h.target],
            hole_id=h.hole_id,
            external_id=h.work_reference,
            source_system="synthetic-benchmark",
            planned_depth_m=h.recorded_max_depth_m,
            recorded_max_depth_m=h.recorded_max_depth_m,
            actual_drilled_m=h.attested_qty_m,
            redrilled_m=ZERO,
            billable_m=h.invoiced_qty_m,
            accepted_m=h.attested_qty_m,
            status="completed",
            notes=h.discrepancy_note,
            created_by=user.id,
        )
        db.add(dh)
        db.flush()
        hole_map[h.work_reference] = dh.id

    contract = Contract(
        org_id=body.org_id,
        site_id=body.site_id,
        contractor_id=contractor.id,
        title="Synthetic Exploration Drilling Contract (SA Benchmark)",
    )
    db.add(contract)
    db.flush()
    cv = ContractVersion(
        contract_id=contract.id,
        version_no=1,
        created_by=preparer_id,
        approved_by=approver_id,
        approved_at=datetime.now(UTC),
        effective_from=_dt("2026-08-01T00:00:00Z"),
        effective_to=_dt("2026-12-31T23:59:59Z"),
        currency=CONTRACT_CURRENCY,
        status="approved",
        lifecycle_status="active",
    )
    db.add(cv)
    db.flush()
    db.add(
        RateLine(
            contract_version_id=cv.id,
            work_code=CONTRACT_WORK_CODE,
            unit=CONTRACT_UNIT,
            rate=CONTRACT_RATE,
        )
    )
    invoice = Invoice(
        org_id=body.org_id,
        site_id=body.site_id,
        contract_id=contract.id,
        contractor_id=contractor.id,
        supplier_invoice_no="SA-BENCH-INV-001",
        currency=CONTRACT_CURRENCY,
        status="imported",
        created_by=user.id,
    )
    db.add(invoice)
    db.flush()
    line_objs: list[InvoiceLine] = []
    for n, h in enumerate(SA_DRILLING_HOLES, 1):
        il = InvoiceLine(
            invoice_id=invoice.id,
            line_no=n,
            work_code=CONTRACT_WORK_CODE,
            work_reference=h.work_reference,
            description=resolve_line_description(
                None,
                work_code=CONTRACT_WORK_CODE,
                unit=CONTRACT_UNIT,
                contract_title=contract.title,
            ),
            service_date=_dt(h.service_date),
            quantity=h.invoiced_qty_m,
            unit=CONTRACT_UNIT,
            unit_price=h.invoiced_rate,
            amount=h.invoiced_amount,
            drillhole_id=hole_map[h.work_reference],
            programme_id=programme.id,
            external_record_id=h.hole_id,
        )
        db.add(il)
        line_objs.append(il)
    db.flush()

    def _add_ev(h):
        wr = WorkRecord(
            org_id=body.org_id,
            site_id=body.site_id,
            contract_id=contract.id,
            contractor_id=contractor.id,
            work_code=CONTRACT_WORK_CODE,
            work_reference=h.work_reference,
            quantity=h.attested_qty_m,
            unit=CONTRACT_UNIT,
            service_date=_dt(h.service_date),
            status="attested",
            created_by=user.id,
            attested_by=verifier_id,
            attested_at=datetime.now(UTC),
            source_type="system_derived",
            evidence_category="drill_log",
            source_system="synthetic-benchmark",
            source_record_id=h.hole_id,
            drillhole_id=hole_map[h.work_reference],
            programme_id=programme.id,
        )
        db.add(wr)
        db.flush()
        return wr

    # Initial 15 evidence records (TEST13 intentionally omitted for Round 1)
    for h in SA_DRILLING_HOLES:
        if h.initial_evidence:
            _add_ev(h)

    from app.models import User as UserModel
    from app.routers.persistence import CreateRunIn, reconcile_invoice

    ap_user = db.get(UserModel, _pick("ap_analyst", set())) or user
    ap_user._memberships = [
        {"id": m.id, "org_id": m.org_id, "site_id": m.site_id, "role": m.role}
        for m in db.query(Membership).filter_by(user_id=ap_user.id).all()
    ]
    run1 = reconcile_invoice(
        CreateRunIn(
            org_id=body.org_id,
            site_id=body.site_id,
            invoice_id=invoice.id,
            idempotency_key="sa-bench-r1",
        ),
        ap_user,
        db,
        commit=False,
    )

    # Supply TEST13 evidence and run Round 2
    test13 = next(h for h in SA_DRILLING_HOLES if not h.initial_evidence)
    _add_ev(test13)
    run2 = reconcile_invoice(
        CreateRunIn(
            org_id=body.org_id,
            site_id=body.site_id,
            invoice_id=invoice.id,
            idempotency_key="sa-bench-r2",
        ),
        ap_user,
        db,
        commit=False,
    )

    # Record 16 finance approvals against Round 2 (10 full, 6 partial)
    r2_results = {
        r.invoice_line_id: r
        for r in db.query(ReconciliationLineResult).filter_by(run_id=run2["id"]).all()
    }
    for il in line_objs:
        res = r2_results[il.id]
        db.add(
            Approval(
                run_id=run2["id"],
                invoice_line_id=il.id,
                decision="approved",
                amount=res.supported_amount,
                reason="Synthetic benchmark approval of contractually supported amount.",
                approver_id=finance_id,
                version=1,
            )
        )
    invoice.status = "approved"
    audit(
        db,
        user,
        programme,
        "demo.sa_drilling_benchmark_seeded",
        {"run1_id": run1["id"], "run2_id": run2["id"]},
    )
    db.commit()
    return {
        "status": "seeded",
        "label": "Synthetic benchmark — not genuine contractor invoices or customer traction.",
        "project_id": project.id,
        "programme_id": programme.id,
        "contract_id": contract.id,
        "invoice_id": invoice.id,
        "run1_id": run1["id"],
        "run2_id": run2["id"],
        "round1": run1,
        "round2": run2,
    }
