"""Supported currencies and their ISO 4217 minor units.

MineAssure stores money as NUMERIC major units and exports integer minor
units. The minor unit is currency specific. USD, ZAR, AUD, AED and ZWG
have two decimal places, JPY has none. Multiplying every amount by 100
would overstate a yen export by two orders of magnitude, so the exponent
is looked up per currency and never assumed.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

SUPPORTED_CURRENCIES: dict[str, int] = {
    "USD": 2,
    "ZAR": 2,
    "AUD": 2,
    "AED": 2,
    "JPY": 0,
    "ZWG": 2,
}

DEFAULT_CURRENCY = "USD"


class CurrencyError(ValueError):
    """The currency is unknown or the amount cannot be converted."""


def normalize_currency(code: str | None) -> str:
    code = (code or "").strip().upper()
    if code not in SUPPORTED_CURRENCIES:
        supported = ", ".join(sorted(SUPPORTED_CURRENCIES))
        raise CurrencyError(
            f"Unsupported currency {code or '(empty)'}. Supported, {supported}"
        )
    return code


def is_supported(code: str | None) -> bool:
    return (code or "").strip().upper() in SUPPORTED_CURRENCIES


def minor_units(code: str) -> int:
    return SUPPORTED_CURRENCIES[normalize_currency(code)]


def to_minor(amount: Decimal, code: str) -> int:
    """Convert a major-unit amount to integer minor units for one currency."""
    exponent = minor_units(code)
    scaled = (Decimal(amount) * (Decimal(10) ** exponent)).quantize(
        Decimal(1), rounding=ROUND_HALF_UP
    )
    return int(scaled)


def from_minor(amount: int, code: str) -> Decimal:
    exponent = minor_units(code)
    return (Decimal(amount) / (Decimal(10) ** exponent)).quantize(
        Decimal(1).scaleb(-exponent)
    )


def amount_quantum(code: str) -> Decimal:
    """The smallest representable major-unit step, 1 for JPY, 0.01 for USD."""
    return Decimal(1).scaleb(-minor_units(code))
