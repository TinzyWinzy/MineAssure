"""Exact value objects for the assurance core.

Money, rates and quantities are decimals with an explicit currency or unit.
A mismatch is an error, never a silent conversion. Dates are half open
intervals, so an effective period never double counts its boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal

MONEY_QUANTUM = Decimal("0.01")
RATE_QUANTUM = Decimal("0.000001")
QUANTITY_QUANTUM = Decimal("0.000001")


class AssuranceValueError(ValueError):
    """Raised when a value cannot be represented without ambiguity."""


def _quantize(value: Decimal | int | str, quantum: Decimal, label: str) -> Decimal:
    if not isinstance(value, Decimal):
        value = Decimal(str(value))
    if not value.is_finite():
        raise AssuranceValueError(f"{label} must be finite")
    return value.quantize(quantum, rounding=ROUND_HALF_EVEN)


def _currency(code: str) -> str:
    normalized = code.strip().upper()
    if len(normalized) != 3 or not normalized.isalpha():
        raise AssuranceValueError(f"currency must be a three letter code, got {code!r}")
    return normalized


def _unit(code: str) -> str:
    normalized = code.strip()
    if not normalized:
        raise AssuranceValueError("unit must not be empty")
    return normalized


@dataclass(frozen=True, slots=True)
class Money:
    """An exact monetary amount in one currency."""

    amount: Decimal
    currency: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "amount", _quantize(self.amount, MONEY_QUANTUM, "money")
        )
        object.__setattr__(self, "currency", _currency(self.currency))

    @classmethod
    def zero(cls, currency: str) -> Money:
        return cls(Decimal(0), currency)

    def _check(self, other: Money) -> None:
        if self.currency != other.currency:
            raise AssuranceValueError(
                f"currency mismatch, {self.currency} against {other.currency}"
            )

    def __add__(self, other: Money) -> Money:
        self._check(other)
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other: Money) -> Money:
        self._check(other)
        return Money(self.amount - other.amount, self.currency)

    def __neg__(self) -> Money:
        return Money(-self.amount, self.currency)

    def __mul__(self, factor: Decimal | int) -> Money:
        return Money(self.amount * Decimal(factor), self.currency)

    def __lt__(self, other: Money) -> bool:
        self._check(other)
        return self.amount < other.amount

    def __le__(self, other: Money) -> bool:
        self._check(other)
        return self.amount <= other.amount

    def __gt__(self, other: Money) -> bool:
        self._check(other)
        return self.amount > other.amount

    def __ge__(self, other: Money) -> bool:
        self._check(other)
        return self.amount >= other.amount

    @property
    def is_zero(self) -> bool:
        return self.amount == 0

    @property
    def is_negative(self) -> bool:
        return self.amount < 0


@dataclass(frozen=True, slots=True)
class Quantity:
    """A measured quantity in one unit of measure."""

    value: Decimal
    unit: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "value", _quantize(self.value, QUANTITY_QUANTUM, "quantity")
        )
        object.__setattr__(self, "unit", _unit(self.unit))
        if self.value < 0:
            raise AssuranceValueError("quantity must not be negative")

    def __add__(self, other: Quantity) -> Quantity:
        if self.unit != other.unit:
            raise AssuranceValueError(
                f"unit mismatch, {self.unit} against {other.unit}"
            )
        return Quantity(self.value + other.value, self.unit)

    def __lt__(self, other: Quantity) -> bool:
        if self.unit != other.unit:
            raise AssuranceValueError(
                f"unit mismatch, {self.unit} against {other.unit}"
            )
        return self.value < other.value

    def __le__(self, other: Quantity) -> bool:
        if self.unit != other.unit:
            raise AssuranceValueError(
                f"unit mismatch, {self.unit} against {other.unit}"
            )
        return self.value <= other.value


@dataclass(frozen=True, slots=True)
class Rate:
    """A price per unit of measure in one currency."""

    amount: Decimal
    currency: str
    unit: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "amount", _quantize(self.amount, RATE_QUANTUM, "rate"))
        object.__setattr__(self, "currency", _currency(self.currency))
        object.__setattr__(self, "unit", _unit(self.unit))

    def apply(self, quantity: Quantity) -> Money:
        if self.unit != quantity.unit:
            raise AssuranceValueError(
                f"rate unit {self.unit} cannot price quantity unit {quantity.unit}"
            )
        return Money(self.amount * quantity.value, self.currency)


@dataclass(frozen=True, slots=True)
class DateInterval:
    """A half open date interval, start inclusive and end exclusive.

    An open ended interval has no end. The end is exclusive so adjacent
    contract versions never both claim the same service day.
    """

    start: date
    end: date | None = None

    def __post_init__(self) -> None:
        if self.end is not None and self.end <= self.start:
            raise AssuranceValueError("interval end must be after its start")

    def contains(self, day: date) -> bool:
        if day < self.start:
            return False
        return self.end is None or day < self.end

    def covers(self, other: DateInterval) -> bool:
        if other.start < self.start:
            return False
        if self.end is None:
            return True
        return other.end is not None and other.end <= self.end

    def overlaps(self, other: DateInterval) -> bool:
        latest_start = max(self.start, other.start)
        earliest_end = min(
            self.end or date.max,
            other.end or date.max,
        )
        return latest_start < earliest_end
