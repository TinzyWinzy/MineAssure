"""Supported currencies and ISO 4217 minor units."""

from decimal import Decimal

import pytest

from app.currencies import (
    SUPPORTED_CURRENCIES,
    CurrencyError,
    amount_quantum,
    from_minor,
    minor_units,
    normalize_currency,
    to_minor,
)

CODES = ["USD", "ZAR", "AUD", "AED", "JPY", "ZWG"]


@pytest.mark.parametrize("code", CODES)
def test_every_requested_currency_is_supported(code):
    assert normalize_currency(code.lower()) == code
    assert code in SUPPORTED_CURRENCIES


def test_minor_units_are_currency_specific():
    assert minor_units("JPY") == 0
    for code in ("USD", "ZAR", "AUD", "AED", "ZWG"):
        assert minor_units(code) == 2


def test_to_minor_respects_the_exponent():
    assert to_minor(Decimal(30000), "USD") == 3000000
    assert to_minor(Decimal(30000), "JPY") == 30000
    assert to_minor(Decimal("1234.5"), "JPY") == 1235  # half up
    assert to_minor(Decimal(1234), "ZWG") == 123400


def test_from_minor_round_trips():
    for code in CODES:
        assert to_minor(from_minor(12345, code), code) == 12345


def test_amount_quantum_matches_the_exponent():
    assert amount_quantum("USD") == Decimal("0.01")
    assert amount_quantum("JPY") == Decimal(1)


def test_unsupported_currency_is_rejected():
    with pytest.raises(CurrencyError):
        normalize_currency("EUR")
    with pytest.raises(CurrencyError):
        to_minor(Decimal(1), "EUR")
