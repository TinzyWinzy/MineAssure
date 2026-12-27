"""Deterministic financial reconciliation engine.

Pure functions operating on Decimal. No DB, no IO. Repeatable for same inputs.
"""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from app.currencies import SUPPORTED_CURRENCIES, amount_quantum

ZERO = Decimal(0)


@dataclass
class InvoiceLineInput:
    line_id: str
    quantity: Decimal
    unit: str
    unit_price: Decimal  # invoiced rate
    service_date: object | None = None
    work_code: str | None = None
    work_reference: str | None = None


@dataclass
class ContractVersionInput:
    id: str
    status: str
    effective_from: object
    effective_to: object | None
    currency: str
    rate_lines: list[dict] = field(default_factory=list)
    # rate_lines: list of {work_code, unit, rate, cap_hours, minimum_hours, standby_rate, standby_explicit, minimum_explicit}
    lifecycle_status: str | None = None
    tax_treatment: str = "none"
    tax_rate_percent: Decimal = Decimal(0)


@dataclass
class WorkEvidence:
    work_record_id: str
    work_code: str
    quantity: Decimal
    unit: str
    service_date: object
    verified: bool = True


@dataclass(frozen=True)
class InvoiceFingerprint:
    invoice_id: str
    contractor_id: str
    supplier_invoice_no: str
    work_code: str | None
    unit: str
    quantity: Decimal
    unit_price: Decimal
    service_date: object | None = None


@dataclass(frozen=True)
class SuspectedDuplicate:
    invoice_id: str
    supplier_invoice_no: str
    basis: str


def normalize_invoice_reference(value: str | None) -> str:
    """Reduce a supplier reference to comparable alphanumerics.

    Rekeyed duplicates often differ only in case, separators or leading
    zeroes, for example INV-0012, inv 0012 and INV0012. Exact reference
    rejection at invoice creation cannot see those variants.
    """
    if not value:
        return ""
    compact = "".join(char for char in value.upper() if char.isalnum())
    if not compact:
        return ""
    stripped = compact.lstrip("0")
    return stripped or "0"


def _fingerprint_date(value: object | None) -> str | None:
    if value is None:
        return None
    return str(value)[:10] or None


def find_suspected_duplicate(
    current: InvoiceFingerprint, priors: list[InvoiceFingerprint]
) -> SuspectedDuplicate | None:
    """Find a deterministic duplicate candidate under PRD rule R003.

    A match is an exact line fingerprint for the same contractor on the
    same service date, or the same normalised supplier reference for the
    same contractor and work code under a different invoice. The result
    is a candidate for investigation. It is not proof of duplication and
    it changes no amount in reconcile_line.
    """
    current_reference = normalize_invoice_reference(current.supplier_invoice_no)
    for prior in sorted(priors, key=lambda item: item.invoice_id):
        if prior.invoice_id == current.invoice_id:
            continue
        if prior.contractor_id != current.contractor_id:
            continue
        exact_fingerprint = (
            current.work_code is not None
            and prior.work_code == current.work_code
            and prior.unit == current.unit
            and prior.quantity == current.quantity
            and prior.unit_price == current.unit_price
            and _fingerprint_date(prior.service_date) is not None
            and _fingerprint_date(prior.service_date)
            == _fingerprint_date(current.service_date)
        )
        reference_match = (
            current.work_code is not None
            and prior.work_code == current.work_code
            and current_reference != ""
            and normalize_invoice_reference(prior.supplier_invoice_no)
            == current_reference
        )
        if exact_fingerprint:
            return SuspectedDuplicate(
                prior.invoice_id, prior.supplier_invoice_no, "exact_fingerprint"
            )
        if reference_match:
            return SuspectedDuplicate(
                prior.invoice_id, prior.supplier_invoice_no, "normalised_reference"
            )
    return None


@dataclass
class LineReconciliation:
    invoice_line_id: str
    invoiced_amount: Decimal
    supported_amount: Decimal
    unverified_amount: Decimal
    quantified_variance: Decimal
    approved_amount: Decimal
    findings: list[dict] = field(default_factory=list)
    explanation: str = ""
    tax_amount: Decimal = Decimal(0)
    supported_ex_tax_amount: Decimal | None = None
    gross_supported_amount: Decimal | None = None
    minimum_applied: bool = False
    evidence_status: str = "fully_verified"


def select_contract_version(
    versions: list[ContractVersionInput], service_date
) -> ContractVersionInput | None:
    """Select approved version effective on service_date."""
    candidates = [
        v
        for v in versions
        if v.status == "approved"
        and (
            v.lifecycle_status is None
            or v.lifecycle_status in ("approved", "active", "draft")
        )
        and v.effective_from <= service_date
        and (v.effective_to is None or service_date <= v.effective_to)
    ]
    if not candidates:
        return None
    # latest effective_from
    best = candidates[0]
    for c in candidates[1:]:
        if c.effective_from > best.effective_from:  # type: ignore[operator]
            best = c
    return best


def find_rate_line(
    version: ContractVersionInput | None, work_code: str | None
) -> dict | None:
    """Match a rate line by explicit work code.

    A missing work code must not bind to an arbitrary rate line. The old
    wildcard behaviour let an invoice line without a code inherit the
    first contract rate, which is a false-support path in a financial
    system. Unsupported inputs are unverified instead.
    """
    if version is None or work_code is None:
        return None
    for rl in version.rate_lines:
        if rl.get("work_code") == work_code:
            return rl
    return None


def reconcile_line(
    inv_line: InvoiceLineInput,
    contract_version: ContractVersionInput | None,
    verified_qty: Decimal,
    evidence_work_refs: list[str],
    duplicate_invoice: bool = False,
    duplicate_work_ref: bool = False,
    service_out_of_contract: bool = False,
    suspected_duplicate: SuspectedDuplicate | None = None,
    evidence_disputed: bool = False,
    evidence_expired: bool = False,
) -> LineReconciliation:
    if any(
        not x.is_finite() or x < ZERO
        for x in (inv_line.quantity, inv_line.unit_price, verified_qty)
    ):
        raise ValueError("Amounts and quantities must be finite and nonnegative")
    invoiced_qty = inv_line.quantity
    invoiced_rate = inv_line.unit_price
    currency = contract_version.currency if contract_version else "USD"
    quantum = (
        amount_quantum(currency)
        if currency in SUPPORTED_CURRENCIES
        else Decimal("0.01")
    )
    invoiced_amount = (invoiced_qty * invoiced_rate).quantize(
        quantum, rounding=ROUND_HALF_UP
    )
    tax_treatment = (
        contract_version.tax_treatment if contract_version else "none"
    ) or "none"
    tax_rate_percent = (
        Decimal(str(contract_version.tax_rate_percent))
        if contract_version and contract_version.tax_rate_percent is not None
        else ZERO
    )
    if tax_treatment not in ("none", "inclusive", "exclusive"):
        raise ValueError("Unsupported tax treatment")
    if (
        not tax_rate_percent.is_finite()
        or tax_rate_percent < ZERO
        or tax_rate_percent > Decimal(1000)
    ):
        raise ValueError("Tax rate percent must be finite and between 0 and 1000")

    findings: list[dict] = []

    # Contract date check
    if service_out_of_contract:
        findings.append(
            {
                "rule_code": "R004",
                "severity": "high",
                "message": "Service date outside approved contract window.",
            }
        )

    # Rate line
    approved_contract = (
        contract_version is not None
        and contract_version.status == "approved"
        and (
            contract_version.lifecycle_status is None
            or contract_version.lifecycle_status in ("approved", "active", "draft")
        )
        and contract_version.currency in SUPPORTED_CURRENCIES
    )
    rate_line = (
        find_rate_line(contract_version, inv_line.work_code)
        if approved_contract
        else None
    )
    if rate_line and rate_line.get("unit") != inv_line.unit:
        rate_line = None
    contract_rate = Decimal(str(rate_line["rate"])) if rate_line else Decimal(0)

    # R001 rate
    if contract_rate > 0 and invoiced_rate != contract_rate:
        findings.append(
            {
                "rule_code": "R001",
                "severity": "medium",
                "message": f"Invoiced rate {invoiced_rate} differs from contract rate {contract_rate}.",
                "quantified_amount": (
                    invoiced_qty * (invoiced_rate - contract_rate)
                ).quantize(Decimal("0.000001")),
            }
        )

    # Determine explicit evidence completeness status (P0-002).
    # Missing evidence MUST NOT automatically establish that zero work was
    # delivered. Only an attested zero-quantity record marks explicitly_zero.
    if evidence_disputed:
        evidence_status = "disputed"
    elif evidence_expired:
        evidence_status = "expired_or_invalidated"
    elif not evidence_work_refs:
        evidence_status = "quantity_unknown"
    elif verified_qty <= ZERO:
        evidence_status = "explicitly_zero"
    elif verified_qty < invoiced_qty:
        evidence_status = "partially_verified"
    else:
        evidence_status = "fully_verified"

    # R002 quantity — when evidence is missing or invalidated, do NOT
    # populate quantified_amount so downstream consumers cannot double-count
    # unverified exposure alongside R007 or confirmed variance (P0-002).
    if verified_qty < invoiced_qty:
        if evidence_status in (
            "quantity_unknown",
            "disputed",
            "expired_or_invalidated",
        ):
            findings.append(
                {
                    "rule_code": "R002",
                    "severity": "medium",
                    "message": (
                        f"Invoiced quantity {invoiced_qty} cannot be verified "
                        "because supporting operational evidence has not been supplied "
                        "(quantity unknown — not confirmed zero delivery)."
                    ),
                    "quantified_amount": None,
                }
            )
        else:
            findings.append(
                {
                    "rule_code": "R002",
                    "severity": "medium",
                    "message": f"Invoiced quantity {invoiced_qty} exceeds verified quantity {verified_qty}.",
                    "quantified_amount": (
                        (invoiced_qty - verified_qty) * contract_rate
                    ).quantize(Decimal("0.000001"))
                    if contract_rate > 0
                    else None,
                }
            )

    # R003 duplicates
    if duplicate_invoice:
        findings.append(
            {
                "rule_code": "R003",
                "severity": "high",
                "message": "Duplicate invoice reference detected.",
            }
        )
    if duplicate_work_ref:
        findings.append(
            {
                "rule_code": "R003",
                "severity": "high",
                "message": "Same work reference billed by another invoice.",
            }
        )
    if suspected_duplicate is not None:
        # PRD R003 says flag the candidate and do not auto reject. A
        # fingerprint match carries no quantified amount because a
        # candidate is not a proven duplicate and must never be summed
        # as a saving or a loss.
        findings.append(
            {
                "rule_code": "R003",
                "severity": "high",
                "message": (
                    "Suspected duplicate candidate matches invoice "
                    f"{suspected_duplicate.invoice_id} by "
                    f"{suspected_duplicate.basis}. Candidate only and AP "
                    "investigation is required before payment."
                ),
            }
        )

    # R007 document gaps
    if not evidence_work_refs:
        findings.append(
            {
                "rule_code": "R007",
                "severity": "medium",
                "message": "Missing supporting evidence documents.",
            }
        )

    # Determine supported/unverified/quantified
    supported_qty = min(invoiced_qty, verified_qty)
    supported_qty = max(supported_qty, ZERO)
    # cap at verified available
    supported_qty = min(supported_qty, verified_qty)
    supported_qty = min(supported_qty, invoiced_qty)

    eligible = (
        approved_contract
        and rate_line is not None
        and not service_out_of_contract
        and not duplicate_invoice
        and not duplicate_work_ref
        and bool(evidence_work_refs)
        and not evidence_disputed
        and not evidence_expired
    )
    if rate_line and rate_line.get("cap_hours") is not None:
        supported_qty = min(supported_qty, Decimal(str(rate_line["cap_hours"])))
    minimum_applied = False
    if (
        eligible
        and verified_qty > ZERO
        and rate_line
        and rate_line.get("minimum_explicit")
        and rate_line.get("minimum_hours") is not None
    ):
        minimum_qty = Decimal(str(rate_line["minimum_hours"]))
        if minimum_qty > supported_qty:
            raised_qty = min(invoiced_qty, minimum_qty)
            if rate_line.get("cap_hours") is not None:
                raised_qty = min(raised_qty, Decimal(str(rate_line["cap_hours"])))
            if raised_qty > supported_qty:
                supported_qty = raised_qty
                minimum_applied = True
    if verified_qty <= ZERO or not eligible:
        # no evidence -> unverified, quantified variance undetermined (0)
        supported_amount = ZERO
        unverified_amount = invoiced_amount
        quantified_variance = ZERO
    else:
        supported_amount = min(
            invoiced_amount,
            (supported_qty * contract_rate).quantize(quantum, rounding=ROUND_HALF_UP),
        )
        unverified_amount = ZERO
        # quantified variance = invoiced - supported, nonnegative, single non-double-counted
        diff = invoiced_amount - supported_amount
        quantified_variance = max(ZERO, diff)

    if minimum_applied:
        if supported_qty >= invoiced_qty:
            findings = [
                finding for finding in findings if finding["rule_code"] != "R002"
            ]
        findings.append(
            {
                "rule_code": "R009",
                "severity": "info",
                "message": (
                    "Explicit contract minimum applied to the supported quantity. "
                    "The minimum cannot exceed the invoiced quantity."
                ),
            }
        )

    tax_fraction = tax_rate_percent / Decimal(100)
    if supported_amount == ZERO or tax_treatment == "none" or tax_fraction == ZERO:
        tax_amount = ZERO
        supported_ex_tax_amount = supported_amount
        gross_supported_amount = supported_amount
    elif tax_treatment == "inclusive":
        gross_supported_amount = supported_amount
        supported_ex_tax_amount = (
            gross_supported_amount / (Decimal(1) + tax_fraction)
        ).quantize(quantum, rounding=ROUND_HALF_UP)
        tax_amount = gross_supported_amount - supported_ex_tax_amount
    else:
        supported_ex_tax_amount = supported_amount
        tax_amount = (supported_amount * tax_fraction).quantize(
            quantum, rounding=ROUND_HALF_UP
        )
        gross_supported_amount = supported_ex_tax_amount + tax_amount

    # caps (R008) - if cap_hours present and invoiced_qty exceeds
    if rate_line and rate_line.get("cap_hours") is not None:
        cap = Decimal(str(rate_line["cap_hours"]))
        if invoiced_qty > cap:
            findings.append(
                {
                    "rule_code": "R008",
                    "severity": "medium",
                    "message": f"Invoiced quantity exceeds cap {cap}.",
                }
            )

    # variations (R006) placeholder: if contract version approved variations not in rate, note
    # (handled by caller)

    approved_amount = ZERO  # human approval required

    if not approved_contract or rate_line is None:
        findings.append(
            {
                "rule_code": "R006",
                "severity": "high",
                "message": "No approved matching contract rate for this work code and unit. Amount is unverified.",
            }
        )

    explanation = (
        f"invoiced={invoiced_amount}; supported={supported_amount}; "
        f"unverified={unverified_amount}; quantified_variance={quantified_variance}; "
        f"contract_rate={contract_rate}; verified_qty={verified_qty}; "
        f"evidence_status={evidence_status}"
    )
    if minimum_applied:
        explanation += "; minimum_applied=True"
    if tax_treatment != "none":
        explanation += (
            f"; tax_treatment={tax_treatment}; tax_amount={tax_amount}; "
            f"supported_ex_tax={supported_ex_tax_amount}; gross_supported={gross_supported_amount}"
        )

    return LineReconciliation(
        invoice_line_id=inv_line.line_id,
        invoiced_amount=invoiced_amount,
        supported_amount=supported_amount,
        unverified_amount=unverified_amount,
        quantified_variance=quantified_variance,
        approved_amount=approved_amount,
        findings=findings,
        explanation=explanation,
        tax_amount=tax_amount,
        supported_ex_tax_amount=supported_ex_tax_amount,
        gross_supported_amount=gross_supported_amount,
        minimum_applied=minimum_applied,
        evidence_status=evidence_status,
    )
