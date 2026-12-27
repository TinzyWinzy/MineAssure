"""Independent held-out financial validation for MineAssure.

The scenario generator and reference calculator in this file are deliberately
separate from apps/api/app/engine.py. They derive expected amounts from the
documented financial semantics in docs/financial-semantics.md, then compare
those expectations against the application's pure reconciliation function.

This is a verification harness, not application logic. It does not tune the
engine to any individual case. Unsupported policy areas are reported as such.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.engine import ContractVersionInput, InvoiceLineInput, reconcile_line  # noqa: E402

ZERO = Decimal("0")
HUNDRED = Decimal("100")


def quantum(currency: str) -> Decimal:
    """Independent ISO 4217 minor-unit lookup for the currencies in scope."""
    return Decimal("1") if currency == "JPY" else Decimal("0.01")


def q(value: Decimal, currency: str) -> Decimal:
    return value.quantize(quantum(currency), rounding=ROUND_HALF_UP)


def reference_calculate(case: dict) -> dict:
    """Reference financial semantics derived from documentation, not app.engine."""
    currency = case["currency"]
    inv_qty = Decimal(case["invoiced_qty"])
    inv_rate = Decimal(case["invoiced_rate"])
    contract_rate = (
        Decimal(case["contract_rate"]) if case["contract_rate"] is not None else None
    )
    verified_qty = Decimal(case["verified_qty"])
    has_refs = bool(case["evidence_refs"])
    eligible_contract = case["contract_status"] == "approved" and contract_rate is not None
    rate_line_ok = (
        eligible_contract
        and case["contract_work_code"] == case["invoice_work_code"]
        and case["contract_unit"] == case["invoice_unit"]
    )
    eligible = (
        rate_line_ok
        and not case["service_out_of_contract"]
        and not case["duplicate_invoice"]
        and not case["duplicate_work_ref"]
        and has_refs
    )
    invoiced = q(inv_qty * inv_rate, currency)

    # Independent evidence status classification.
    if not has_refs:
        evidence_status = "quantity_unknown"
    elif verified_qty <= ZERO:
        evidence_status = "explicitly_zero"
    elif verified_qty < inv_qty:
        evidence_status = "partially_verified"
    else:
        evidence_status = "fully_verified"

    supported_qty = min(inv_qty, verified_qty)
    cap = case["cap"]
    if cap is not None:
        supported_qty = min(supported_qty, Decimal(cap))

    minimum_applied = False
    minimum = case["minimum"]
    if (
        eligible
        and verified_qty > ZERO
        and case["minimum_explicit"]
        and minimum is not None
        and Decimal(minimum) > supported_qty
    ):
        raised = min(inv_qty, Decimal(minimum))
        if cap is not None:
            raised = min(raised, Decimal(cap))
        if raised > supported_qty:
            supported_qty = raised
            minimum_applied = True

    if verified_qty <= ZERO or not eligible:
        supported = ZERO
        unverified = invoiced
        variance = ZERO
    else:
        supported = min(invoiced, q(supported_qty * contract_rate, currency))
        unverified = ZERO
        variance = max(ZERO, invoiced - supported)

    tax_fraction = Decimal(case["tax_rate_percent"]) / HUNDRED
    if supported == ZERO or case["tax_treatment"] == "none" or tax_fraction == ZERO:
        tax = ZERO
    elif case["tax_treatment"] == "inclusive":
        ex_tax = q(supported / (Decimal(1) + tax_fraction), currency)
        tax = supported - ex_tax
    else:
        tax = q(supported * tax_fraction, currency)

    return {
        "invoiced_amount": invoiced,
        "supported_amount": supported,
        "unverified_amount": unverified,
        "quantified_variance": variance,
        "tax_amount": tax,
        "evidence_status": evidence_status,
        "minimum_applied": minimum_applied,
        "eligible": eligible,
    }


def make_case(index: int, category: str, **overrides) -> dict:
    """Build one unfamiliar synthetic scenario with a unique work reference."""
    work_code = overrides.get("invoice_work_code", "RC-DRILL")
    unit = overrides.get("invoice_unit", "metre")
    currency = overrides.get("currency", "USD")
    case = {
        "id": f"HO-{category.upper().replace(' ', '-')}-{index:03d}",
        "category": category,
        "currency": currency,
        "invoice_work_code": work_code,
        "invoice_unit": unit,
        "contract_work_code": work_code,
        "contract_unit": unit,
        "contract_status": "approved",
        "contract_rate": "150.00",
        "invoiced_qty": "120",
        "invoiced_rate": "150.00",
        "verified_qty": "120",
        "evidence_refs": [f"EV-HO-{index:03d}-A"],
        "duplicate_invoice": False,
        "duplicate_work_ref": False,
        "service_out_of_contract": False,
        "cap": None,
        "minimum": None,
        "minimum_explicit": False,
        "tax_treatment": "none",
        "tax_rate_percent": "0",
        "unsupported": False,
    }
    case.update(overrides)
    return case


def build_scenarios() -> list[dict]:
    cases: list[dict] = []
    i = 0

    def add(category: str, **overrides):
        nonlocal i
        i += 1
        cases.append(make_case(i, category, **overrides))

    # 1. Correct claims, multiple units, rates and currencies.
    for qty, rate, unit, currency in [
        ("120", "150.00", "metre", "USD"),
        ("37.5", "240.00", "hour", "USD"),
        ("8", "1850.00", "shift", "AUD"),
        ("2150", "60.00", "tonne", "ZAR"),
        ("12", "980.00", "day", "AED"),
        ("400", "12.50", "sample", "USD"),
        ("75", "310.00", "trip", "USD"),
        ("140", "225.00", "cubic metre", "USD"),
        ("3", "500000.00", "day", "JPY"),
        ("18.25", "77.75", "hour", "ZWG"),
    ]:
        add(
            "correct_claim",
            invoiced_qty=qty,
            invoiced_rate=rate,
            contract_rate=rate,
            invoice_unit=unit,
            contract_unit=unit,
            currency=currency,
        )

    # 2. Quantity differences.
    for claimed, verified in [
        ("130", "120"), ("150", "125"), ("100", "80"), ("95.5", "90"),
        ("210", "178"), ("64", "60"), ("312", "300"), ("45.25", "40"),
        ("75", "70"), ("500", "475"),
    ]:
        add("quantity_difference", invoiced_qty=claimed, verified_qty=verified)

    # 3. Rate differences.
    for claimed, contract in [
        ("160.00", "150.00"), ("140.00", "150.00"), ("155.50", "150.00"),
        ("150.01", "150.00"), ("175.00", "160.00"), ("99.99", "100.00"),
        ("205.00", "200.00"), ("150.00", "148.75"), ("310.00", "300.00"),
        ("12.34", "12.00"),
    ]:
        add("rate_difference", invoiced_rate=claimed, contract_rate=contract)

    # 4. Combined differences.
    for claimed, verified, rate, contract in [
        ("130", "120", "160.00", "150.00"),
        ("100", "90", "140.00", "150.00"),
        ("200", "175", "165.00", "150.00"),
        ("88", "80", "155.00", "150.00"),
        ("140", "130", "160.00", "155.00"),
        ("60", "55", "180.00", "175.00"),
        ("250", "225", "152.50", "150.00"),
        ("33", "30", "160.00", "150.00"),
        ("420", "400", "155.00", "150.00"),
        ("12.5", "10", "260.00", "250.00"),
    ]:
        add(
            "combined_difference",
            invoiced_qty=claimed, verified_qty=verified,
            invoiced_rate=rate, contract_rate=contract,
        )

    # 5. Missing evidence.
    for qty in ["100", "10", "250", "12.5", "75", "300", "40", "18", "500", "1"]:
        add("missing_evidence", invoiced_qty=qty, verified_qty="0", evidence_refs=[])

    # 6. Explicit zero quantities.
    for qty in ["100", "50", "12.5", "200", "75", "30", "150", "9"]:
        add("explicit_zero", invoiced_qty=qty, verified_qty="0")

    # 7. Partial evidence.
    for claimed, verified in [
        ("100", "99"), ("100", "50"), ("160", "145"), ("80", "40"),
        ("240", "120"), ("55", "1"), ("300", "275"), ("12", "6"),
        ("75", "74.99"), ("1000", "999"),
    ]:
        add("partial_evidence", invoiced_qty=claimed, verified_qty=verified)

    # 8. Duplicate claims (flags only, no amount mutation).
    for flag in ["duplicate_invoice", "duplicate_work_ref"]:
        for qty in ["100", "120", "75", "50"]:
            add(f"duplicate_{flag}", invoiced_qty=qty, **{flag: True})

    # 9. Changed evidence, round 1 to round 2 on the same line identity.
    for claimed, r1, r2 in [
        ("159", "0", "159"), ("200", "150", "200"), ("120", "0", "120"),
        ("180", "160", "180"), ("90", "80", "90"), ("250", "225", "250"),
        ("40", "0", "40"), ("110", "100", "110"),
    ]:
        add("changed_evidence_r1", invoiced_qty=claimed, verified_qty=r1, evidence_refs=[] if r1 == "0" else [f"EV-R1-{i}"])
        add("changed_evidence_r2", invoiced_qty=claimed, verified_qty=r2)

    # 10. Contract amendments and effective dates.
    for status, out_of_window in [
        ("draft", False), ("superseded", False), ("approved", True),
        ("approved", False), ("draft", True),
    ]:
        for qty in ["100", "125"]:
            add(
                "contract_amendment_or_effective_date",
                contract_status=status,
                service_out_of_contract=out_of_window,
                invoiced_qty=qty,
                verified_qty=qty,
            )

    # 11. Unit mismatches.
    for inv_unit, contract_unit in [
        ("metre", "hour"), ("hour", "day"), ("tonne", "cubic metre"),
        ("sample", "trip"), ("day", "shift"), ("metre", "cubic metre"),
    ]:
        add("unit_mismatch", invoice_unit=inv_unit, contract_unit=contract_unit)

    # 12. Monthly caps.
    for claimed, verified, cap in [
        ("200", "200", "150"), ("200", "180", "150"), ("100", "100", "100"),
        ("99", "99", "100"), ("160", "140", "120"), ("250", "250", "200"),
        ("75", "75", "50"), ("300", "290", "275"),
    ]:
        add("monthly_cap", invoiced_qty=claimed, verified_qty=verified, cap=cap)

    # 13. Minimum quantities.
    for claimed, verified, minimum in [
        ("100", "80", "90"), ("100", "100", "90"), ("70", "60", "80"),
        ("50", "50", "100"), ("120", "100", "110"), ("200", "180", "190"),
        ("80", "40", "60"), ("150", "140", "145"),
    ]:
        add(
            "minimum_quantity",
            invoiced_qty=claimed, verified_qty=verified,
            minimum=minimum, minimum_explicit=True,
        )

    # 14. Standby rates as an explicit separate work code.
    for claimed, verified in [("8", "8"), ("10", "8"), ("12", "12"), ("6", "4"), ("24", "20"), ("3", "3")]:
        add(
            "standby_rate",
            invoice_work_code="STANDBY",
            contract_work_code="STANDBY",
            invoice_unit="hour",
            contract_unit="hour",
            invoiced_qty=claimed,
            verified_qty=verified,
            invoiced_rate="95.00",
            contract_rate="95.00",
        )

    # 15. Tax treatments.
    for treatment, pct, qty in [
        ("exclusive", "15", "100"), ("inclusive", "15", "100"),
        ("exclusive", "10", "120"), ("inclusive", "10", "120"),
        ("exclusive", "7.5", "80"), ("inclusive", "7.5", "80"),
        ("none", "15", "100"), ("exclusive", "0", "100"),
    ]:
        add("tax_treatment", tax_treatment=treatment, tax_rate_percent=pct, invoiced_qty=qty)

    # 16. Rounding and decimal precision.
    for qty, rate, contract, currency in [
        ("1", "0.005", "0.005", "USD"),
        ("3", "0.005", "0.005", "USD"),
        ("1", "100.005", "100.005", "USD"),
        ("1.005", "100.00", "100.00", "USD"),
        ("3", "100.004", "100.004", "USD"),
        ("2", "150.005", "150.005", "JPY"),
        ("1.5", "0.01", "0.01", "JPY"),
        ("10", "123.456", "123.456", "ZAR"),
        ("7", "99.995", "99.995", "AED"),
        ("11", "0.335", "0.335", "ZWG"),
    ]:
        add(
            "rounding_precision",
            invoiced_qty=qty, invoiced_rate=rate, contract_rate=contract,
            currency=currency,
        )

    # 17. Credits and reversals (explicitly unsupported policy).
    for sign in ["-1", "0"]:
        add(
            "credits_and_reversals_unsupported",
            invoiced_qty=sign,
            contract_rate="150.00",
            unsupported=True,
        )

    return cases


def run() -> dict:
    scenarios = build_scenarios()
    results = []
    for case in scenarios:
        expected = reference_calculate(case)
        contract = None
        if case["contract_status"] == "approved" and case["contract_rate"] is not None:
            rate_line = {
                "work_code": case["contract_work_code"],
                "unit": case["contract_unit"],
                "rate": case["contract_rate"],
            }
            if case["cap"] is not None:
                rate_line["cap_hours"] = case["cap"]
            if case["minimum"] is not None:
                rate_line["minimum_hours"] = case["minimum"]
                rate_line["minimum_explicit"] = case["minimum_explicit"]
            contract = ContractVersionInput(
                id=f"CV-{case['id']}",
                status=case["contract_status"],
                effective_from=datetime(2026, 1, 1, tzinfo=UTC),
                effective_to=None,
                currency=case["currency"],
                rate_lines=[rate_line],
                tax_treatment=case["tax_treatment"],
                tax_rate_percent=Decimal(case["tax_rate_percent"]),
            )
        inv = InvoiceLineInput(
            case["id"],
            Decimal(case["invoiced_qty"]),
            case["invoice_unit"],
            Decimal(case["invoiced_rate"]),
            datetime(2026, 9, 15, tzinfo=UTC),
            case["invoice_work_code"],
            case["id"],
        )
        if case["unsupported"]:
            try:
                actual = reconcile_line(
                    inv, contract, Decimal(case["verified_qty"]), case["evidence_refs"]
                )
                observed = "accepted_or_computed"
            except ValueError as exc:
                observed = f"rejected:{exc}"
            results.append({
                "id": case["id"],
                "category": case["category"],
                "status": "UNSUPPORTED",
                "observed": observed,
            })
            continue

        actual = reconcile_line(
            inv,
            contract,
            Decimal(case["verified_qty"]),
            case["evidence_refs"],
            duplicate_invoice=case["duplicate_invoice"],
            duplicate_work_ref=case["duplicate_work_ref"],
            service_out_of_contract=case["service_out_of_contract"],
        )
        fields = ["invoiced_amount", "supported_amount", "unverified_amount", "quantified_variance", "tax_amount"]
        mismatches = {}
        for field in fields:
            exp = expected[field]
            got = getattr(actual, field)
            if exp != got:
                mismatches[field] = {"expected": str(exp), "actual": str(got)}
        engine_status = None
        for token in actual.explanation.split("; "):
            if token.startswith("evidence_status="):
                engine_status = token.split("=", 1)[1]
        if engine_status != expected["evidence_status"]:
            mismatches["evidence_status"] = {
                "expected": expected["evidence_status"],
                "actual": engine_status,
            }
        results.append({
            "id": case["id"],
            "category": case["category"],
            "status": "PASS" if not mismatches else "FAIL",
            "mismatches": mismatches,
        })

    supported = [r for r in results if r["status"] != "UNSUPPORTED"]
    passed = [r for r in supported if r["status"] == "PASS"]
    failed = [r for r in supported if r["status"] == "FAIL"]
    by_category = {}
    for category in sorted({r["category"] for r in results}):
        rows = [r for r in results if r["category"] == category]
        by_category[category] = dict(Counter(r["status"] for r in rows))

    return {
        "total_scenarios": len(results),
        "financial_scenarios": len(supported),
        "passed": len(passed),
        "failed": len(failed),
        "unsupported": len(results) - len(supported),
        "accuracy_percent": round(100 * len(passed) / len(supported), 2) if supported else 0,
        "by_category": by_category,
        "failures": failed,
        "unsupported_cases": [r for r in results if r["status"] == "UNSUPPORTED"],
    }


if __name__ == "__main__":
    report = run()
    out = ROOT / "docs" / "research" / "held-out-financial-validation.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in ("failures", "unsupported_cases")}, indent=2))
    if report["failures"]:
        print("FAILURES")
        for failure in report["failures"]:
            print(failure)
