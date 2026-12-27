"""Deterministic engine properties and rate/date boundary golden scenarios."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.engine import (
    ContractVersionInput,
    InvoiceFingerprint,
    InvoiceLineInput,
    find_suspected_duplicate,
    normalize_invoice_reference,
    reconcile_line,
    select_contract_version,
)


def contract(rate="240", status="approved", currency="USD", **changes):
    return ContractVersionInput(
        id="cv-1",
        status=status,
        effective_from=changes.get("effective_from", datetime(2026, 1, 1, tzinfo=UTC)),
        effective_to=changes.get("effective_to"),
        currency=currency,
        rate_lines=[{"work_code": "EQ-HIRE", "unit": "hour", "rate": rate}],
    )


def invoice(quantity="160", rate="250", **changes):
    return InvoiceLineInput(
        line_id="L1",
        quantity=Decimal(quantity),
        unit="hour",
        unit_price=Decimal(rate),
        work_code=changes.get("work_code", "EQ-HIRE"),
        service_date=datetime(2026, 10, 10, tzinfo=UTC),
    )


def test_scenario_a():
    result = reconcile_line(invoice(), contract(), Decimal(145), ["wr-1"])
    assert result.invoiced_amount == Decimal(40000)
    assert result.supported_amount == Decimal(34800)
    assert result.quantified_variance == Decimal(5200)
    assert result.unverified_amount == 0
    assert {"R001", "R002"} <= {finding["rule_code"] for finding in result.findings}


def test_scenario_b():
    result = reconcile_line(invoice("10", "240"), contract(), Decimal(0), [])
    assert result.invoiced_amount == Decimal(2400)
    assert result.unverified_amount == Decimal(2400)
    assert result.quantified_variance == 0
    assert result.supported_amount == 0


def test_effective_date_boundary_and_draft_variation():
    boundary = datetime(2026, 10, 15, tzinfo=UTC)
    old = contract()
    new = contract("255", effective_from=boundary)
    draft = contract("999", status="draft", effective_from=boundary)
    assert (
        select_contract_version(
            [old, new, draft], datetime(2026, 10, 14, tzinfo=UTC)
        ).rate_lines[0]["rate"]
        == "240"
    )
    assert (
        select_contract_version([old, new, draft], boundary).rate_lines[0]["rate"]
        == "255"
    )


@pytest.mark.parametrize("version", [None, contract(status="draft"), contract()])
def test_missing_unapproved_or_mismatched_terms_are_unverified(version):
    inv = invoice(
        work_code="OTHER" if version and version.status == "approved" else "EQ-HIRE"
    )
    result = reconcile_line(inv, version, Decimal(145), ["wr-1"])
    assert result.supported_amount == 0
    assert result.unverified_amount == result.invoiced_amount
    assert result.quantified_variance == 0


def test_out_of_contract_is_unverified():
    result = reconcile_line(
        invoice(), contract(), Decimal(145), ["wr-1"], service_out_of_contract=True
    )
    assert result.supported_amount == 0
    assert result.unverified_amount == result.invoiced_amount
    assert any(f["rule_code"] == "R004" for f in result.findings)


@pytest.mark.parametrize(
    ("unit", "quantity", "verified", "rate", "contract_rate", "supported"),
    [
        ("tonne", "100", "90", "13", "12", "1080.00"),
        ("metre", "250", "240", "45", "40", "9600.00"),
    ],
)
def test_non_hour_units_price_quantity_at_the_unit_rate(
    unit, quantity, verified, rate, contract_rate, supported
):
    inv = InvoiceLineInput(
        line_id="L1",
        quantity=Decimal(quantity),
        unit=unit,
        unit_price=Decimal(rate),
        work_code="EQ-HIRE",
        service_date=datetime(2026, 10, 10, tzinfo=UTC),
    )
    cv = ContractVersionInput(
        id="cv-1",
        status="approved",
        effective_from=datetime(2026, 1, 1, tzinfo=UTC),
        effective_to=None,
        currency="USD",
        rate_lines=[{"work_code": "EQ-HIRE", "unit": unit, "rate": contract_rate}],
    )
    result = reconcile_line(inv, cv, Decimal(verified), ["wr-1"])
    assert result.invoiced_amount == Decimal(quantity) * Decimal(rate)
    assert result.supported_amount == Decimal(supported)
    assert result.quantified_variance == result.invoiced_amount - Decimal(supported)


def test_unit_mismatch_between_contract_and_invoice_is_unverified():
    cv = ContractVersionInput(
        id="cv-1",
        status="approved",
        effective_from=datetime(2026, 1, 1, tzinfo=UTC),
        effective_to=None,
        currency="USD",
        rate_lines=[{"work_code": "EQ-HIRE", "unit": "tonne", "rate": "12"}],
    )
    result = reconcile_line(invoice(), cv, Decimal(145), ["wr-1"])
    assert result.supported_amount == 0
    assert result.unverified_amount == result.invoiced_amount


def fingerprint(
    invoice_id="inv-1", contractor_id="ctr-1", reference="INV-2001", **changes
):
    return InvoiceFingerprint(
        invoice_id=invoice_id,
        contractor_id=contractor_id,
        supplier_invoice_no=reference,
        work_code=changes.get("work_code", "EQ-HIRE"),
        unit=changes.get("unit", "hour"),
        quantity=Decimal(changes.get("quantity", "160")),
        unit_price=Decimal(changes.get("unit_price", "250")),
        service_date=changes.get("service_date", datetime(2026, 10, 10, tzinfo=UTC)),
    )


def test_suspected_duplicate_exact_fingerprint_is_a_candidate_not_an_amount():
    current = fingerprint(invoice_id="inv-2", reference="INV-2002")
    priors = [
        fingerprint(invoice_id="inv-9", reference="INV-2009", quantity="161"),
        fingerprint(invoice_id="inv-1", reference="INV-2001"),
    ]
    match = find_suspected_duplicate(current, priors)
    assert match is not None
    assert match.invoice_id == "inv-1"
    assert match.basis == "exact_fingerprint"

    with_candidate = reconcile_line(
        invoice(), contract(), Decimal(145), ["wr-1"], suspected_duplicate=match
    )
    without_candidate = reconcile_line(invoice(), contract(), Decimal(145), ["wr-1"])
    assert with_candidate.invoiced_amount == without_candidate.invoiced_amount
    assert with_candidate.supported_amount == without_candidate.supported_amount
    assert with_candidate.unverified_amount == without_candidate.unverified_amount
    assert with_candidate.quantified_variance == without_candidate.quantified_variance
    candidates = [
        finding
        for finding in with_candidate.findings
        if "Suspected duplicate candidate" in finding["message"]
    ]
    assert len(candidates) == 1
    assert candidates[0]["rule_code"] == "R003"
    assert candidates[0]["severity"] == "high"
    assert candidates[0].get("quantified_amount") is None


def test_suspected_duplicate_normalised_reference_catches_a_rekeyed_invoice():
    current = fingerprint(
        invoice_id="inv-2",
        reference="inv 0012",
        quantity="10",
        unit_price="240",
        service_date=datetime(2026, 10, 11, tzinfo=UTC),
    )
    prior = fingerprint(invoice_id="inv-1", reference="INV-0012")
    match = find_suspected_duplicate(current, [prior])
    assert match is not None
    assert match.basis == "normalised_reference"
    assert normalize_invoice_reference("INV-0012") == "INV0012"
    assert normalize_invoice_reference("inv 0012") == "INV0012"
    assert normalize_invoice_reference("0012") == normalize_invoice_reference("12")


@pytest.mark.parametrize(
    "changes",
    [
        {"contractor_id": "ctr-other"},
        {"quantity": "159"},
        {"unit_price": "249"},
        {"service_date": datetime(2026, 10, 11, tzinfo=UTC)},
        {"work_code": "OTHER"},
        {"unit": "tonne"},
    ],
)
def test_suspected_duplicate_requires_a_real_fingerprint_match(changes):
    current = fingerprint(invoice_id="inv-2", reference="INV-2002")
    prior = fingerprint(invoice_id="inv-1", reference="INV-2001", **changes)
    assert find_suspected_duplicate(current, [prior]) is None


def test_suspected_duplicate_never_matches_itself():
    current = fingerprint(invoice_id="inv-1", reference="")
    prior = fingerprint(invoice_id="inv-1", reference="")
    assert find_suspected_duplicate(current, [prior]) is None


@pytest.mark.parametrize("quantity", ["0", "0.01", "1", "145", "160", "200"])
@pytest.mark.parametrize("rate", ["1", "239.99", "240", "250", "999.99"])
def test_amount_conservation_and_deterministic_replay(quantity, rate):
    inv = invoice(quantity, rate)
    result = reconcile_line(inv, contract(), Decimal(145), ["wr-1"])
    assert result.supported_amount >= 0
    assert result.supported_amount <= result.invoiced_amount
    assert result.quantified_variance >= 0
    assert (
        result.invoiced_amount
        == result.supported_amount
        + result.unverified_amount
        + result.quantified_variance
    )
    assert result.approved_amount == 0
    assert result == reconcile_line(inv, contract(), Decimal(145), ["wr-1"])


def test_missing_work_code_cannot_bind_an_arbitrary_rate():
    # Without a work code there is no approved rate to match. The line must
    # stay unverified instead of inheriting the first contract rate.
    result = reconcile_line(invoice(work_code=None), contract(), Decimal(160), ["wr-1"])
    codes = {finding["rule_code"] for finding in result.findings}
    assert "R006" in codes
    assert result.supported_amount == 0
    assert result.unverified_amount == result.invoiced_amount


def test_rate_line_is_matched_by_work_code_not_position():
    multi = ContractVersionInput(
        id="cv-multi",
        status="approved",
        effective_from=datetime(2026, 1, 1, tzinfo=UTC),
        effective_to=None,
        currency="USD",
        rate_lines=[
            {"work_code": "EQ-HIRE", "unit": "hour", "rate": Decimal(300)},
            {"work_code": "HAUL", "unit": "hour", "rate": Decimal(200)},
        ],
    )
    inv = InvoiceLineInput(
        line_id="L2",
        quantity=Decimal(10),
        unit="hour",
        unit_price=Decimal(200),
        work_code="HAUL",
        service_date=datetime(2026, 10, 10, tzinfo=UTC),
    )
    result = reconcile_line(inv, multi, Decimal(10), ["wr-1"])
    assert not any(f["rule_code"] == "R001" for f in result.findings)
    assert result.supported_amount == Decimal("2000.00")


@pytest.mark.parametrize("code", ["USD", "ZAR", "AUD", "AED", "JPY", "ZWG"])
def test_every_supported_currency_reconciles(code):
    result = reconcile_line(
        invoice("10", "240"), contract(currency=code), Decimal(10), ["wr-1"]
    )
    assert not any(f["rule_code"] == "R006" for f in result.findings)
    assert result.supported_amount == Decimal(2400)


def test_unsupported_currency_stays_unverified():
    result = reconcile_line(
        invoice("10", "240"), contract(currency="EUR"), Decimal(10), ["wr-1"]
    )
    assert "R006" in {f["rule_code"] for f in result.findings}
    assert result.supported_amount == 0
    assert result.unverified_amount == Decimal("2400.00")


def test_jpy_amounts_have_no_fractional_minor_unit():
    result = reconcile_line(
        invoice("3", "240.5"), contract(currency="JPY"), Decimal(3), ["wr-1"]
    )
    # 721.5 yen rounds half up to 722, and no .50 is left behind.
    assert result.invoiced_amount == Decimal(722)
    assert result.invoiced_amount.as_tuple().exponent == 0


def _version_with(rate_line, **extra):
    return ContractVersionInput(
        id="cv-policy",
        status="approved",
        effective_from=datetime(2026, 1, 1, tzinfo=UTC),
        effective_to=None,
        currency=extra.pop("currency", "USD"),
        rate_lines=[rate_line],
        **extra,
    )


def test_explicit_minimum_raises_supported_quantity_only_with_evidence():
    cv = _version_with(
        {
            "work_code": "EQ-HIRE",
            "unit": "hour",
            "rate": "240",
            "minimum_hours": "10",
            "minimum_explicit": True,
        }
    )
    result = reconcile_line(invoice("10", "240"), cv, Decimal(5), ["wr-1"])
    assert result.supported_amount == Decimal("2400.00")
    assert result.quantified_variance == 0
    assert result.minimum_applied is True
    assert "R009" in {finding["rule_code"] for finding in result.findings}
    assert "R002" not in {finding["rule_code"] for finding in result.findings}

    no_evidence = reconcile_line(invoice("10", "240"), cv, Decimal(0), [])
    assert no_evidence.supported_amount == 0
    assert no_evidence.minimum_applied is False


def test_minimum_without_explicit_policy_does_not_raise_support():
    cv = _version_with(
        {
            "work_code": "EQ-HIRE",
            "unit": "hour",
            "rate": "240",
            "minimum_hours": "10",
            "minimum_explicit": False,
        }
    )
    result = reconcile_line(invoice("10", "240"), cv, Decimal(5), ["wr-1"])
    assert result.supported_amount == Decimal("1200.00")
    assert result.quantified_variance == Decimal("1200.00")
    assert result.minimum_applied is False


def test_tax_inclusive_and_exclusive_decompose_supported_amount():
    rate_line = {"work_code": "EQ-HIRE", "unit": "hour", "rate": "240"}
    inclusive = reconcile_line(
        invoice(),
        _version_with(
            rate_line, tax_treatment="inclusive", tax_rate_percent=Decimal(20)
        ),
        Decimal(145),
        ["wr-1"],
    )
    assert inclusive.supported_amount == Decimal("34800.00")
    assert inclusive.supported_ex_tax_amount == Decimal("29000.00")
    assert inclusive.tax_amount == Decimal("5800.00")
    assert inclusive.gross_supported_amount == Decimal("34800.00")

    exclusive = reconcile_line(
        invoice(),
        _version_with(
            rate_line, tax_treatment="exclusive", tax_rate_percent=Decimal(20)
        ),
        Decimal(145),
        ["wr-1"],
    )
    assert exclusive.supported_ex_tax_amount == Decimal("34800.00")
    assert exclusive.tax_amount == Decimal("6960.00")
    assert exclusive.gross_supported_amount == Decimal("41760.00")


def test_suspended_lifecycle_is_not_selected():
    cv = _version_with(
        {"work_code": "EQ-HIRE", "unit": "hour", "rate": "240"},
        lifecycle_status="suspended",
    )
    assert select_contract_version([cv], datetime(2026, 10, 10, tzinfo=UTC)) is None
    result = reconcile_line(invoice(), cv, Decimal(145), ["wr-1"])
    assert result.supported_amount == 0
    assert result.unverified_amount == result.invoiced_amount


def test_standby_prices_only_as_its_own_explicit_work_code():
    cv = ContractVersionInput(
        id="cv-standby",
        status="approved",
        effective_from=datetime(2026, 1, 1, tzinfo=UTC),
        effective_to=None,
        currency="USD",
        lifecycle_status="active",
        rate_lines=[
            {"work_code": "EQ-HIRE", "unit": "hour", "rate": Decimal(240)},
            {"work_code": "EQ-STANDBY", "unit": "hour", "rate": Decimal(80)},
        ],
    )
    inv = InvoiceLineInput(
        line_id="L9",
        quantity=Decimal(10),
        unit="hour",
        unit_price=Decimal(90),
        work_code="EQ-STANDBY",
        service_date=datetime(2026, 10, 10, tzinfo=UTC),
    )
    result = reconcile_line(inv, cv, Decimal(10), ["wr-standby"])
    assert result.supported_amount == Decimal("800.00")
    assert result.quantified_variance == Decimal("100.00")


@pytest.mark.parametrize(
    ("unit", "quantity", "verified", "supported"),
    [("day", "3", "2", "480.00"), ("sample", "100", "90", "21600.00")],
)
def test_new_governed_units_price_at_the_same_unit_rate(
    unit, quantity, verified, supported
):
    cv = _version_with({"work_code": "ACT-1", "unit": unit, "rate": Decimal(240)})
    inv = InvoiceLineInput(
        line_id="LU",
        quantity=Decimal(quantity),
        unit=unit,
        unit_price=Decimal(240),
        work_code="ACT-1",
        service_date=datetime(2026, 10, 10, tzinfo=UTC),
    )
    result = reconcile_line(inv, cv, Decimal(verified), ["wr-1"])
    assert result.supported_amount == Decimal(supported)


def test_financial_identity_is_never_double_counted():
    # Invoiced must always equal supported + unverified + quantified_variance
    # exactly once. Rule findings (e.g. R002/R001 quantified_amount) are
    # diagnostic only and must never be re-added to the exposure totals.
    cv = contract()
    cases = [
        ("160", "250", Decimal(145), ["wr-1"]),  # with evidence
        ("10", "240", Decimal(0), []),  # no evidence -> unverified
        ("200", "240", Decimal(200), ["wr-1"]),  # fully supported
    ]
    for qty, rate, verified, refs in cases:
        inv = InvoiceLineInput(
            line_id="LI",
            quantity=Decimal(qty),
            unit="hour",
            unit_price=Decimal(rate),
            work_code="EQ-HIRE",
            service_date=datetime(2026, 10, 10, tzinfo=UTC),
        )
        result = reconcile_line(inv, cv, verified, refs)
        assert result.invoiced_amount == (
            result.supported_amount
            + result.unverified_amount
            + result.quantified_variance
        ), f"identity broken for qty={qty} verified={verified}"
        # quantified variance is invoiced - supported, never negative.
        assert result.quantified_variance >= 0
        # finding amounts never duplicate unverified/variance exposure.
        finding_exposure = sum(
            Decimal(str(f.get("quantified_amount") or 0))
            for f in result.findings
            if f.get("quantified_amount") is not None
        )
        assert finding_exposure <= result.invoiced_amount
        assert result.unverified_amount >= 0
        assert result.supported_amount >= 0
