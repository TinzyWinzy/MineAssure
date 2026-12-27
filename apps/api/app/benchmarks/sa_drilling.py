"""Synthetic South Australian drilling benchmark fixture.

Modelled on the controlled end-to-end API benchmark parameters:
- 16 historical drillhole records (aggregate max depth 2,434 m)
- Synthetic contractual rate: USD 150.00 / metre
- 16 invoice lines, 15 initially attested evidence records + 1 later record (TEST13, 159 m)
- 6 deliberately introduced discrepancies summing to USD 8,500.00
- Round 1: invoiced 373,600 / supported 341,250 / unverified 23,850 / variance 8,500
- Round 2: invoiced 373,600 / supported 365,100 / unverified 0 / variance 8,500
- Finance approvals: 365,100 approved, 8,500 outside approval, 10 full / 6 partial

These are controlled synthetic test scenarios — NOT genuine contractor
invoices, actual losses, recovered savings, or customer deployments.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

CONTRACT_RATE = Decimal("150.00")
CONTRACT_UNIT = "metre"
CONTRACT_WORK_CODE = "DRILL"
CONTRACT_CURRENCY = "USD"
SERVICE_DATE_BASE = "2026-09"


@dataclass(frozen=True)
class BenchmarkDrillhole:
    hole_id: str
    work_reference: str
    target: str
    recorded_max_depth_m: Decimal
    invoiced_qty_m: Decimal
    invoiced_rate: Decimal
    attested_qty_m: Decimal
    initial_evidence: bool
    service_date: str
    discrepancy_note: str | None = None

    @property
    def invoiced_amount(self) -> Decimal:
        return (self.invoiced_qty_m * self.invoiced_rate).quantize(Decimal("0.01"))

    @property
    def supported_round2(self) -> Decimal:
        return (min(self.invoiced_qty_m, self.attested_qty_m) * CONTRACT_RATE).quantize(
            Decimal("0.01")
        )


# 16 drillholes whose recorded_max_depth_m sums to EXACTLY 2,434 m.
# TEST13 = 159 m (missing evidence in Round 1 -> 159 * 150 = USD 23,850 unverified).
# 6 discrepancy lines sum to EXACTLY USD 8,500.00:
#   TEST02: quantity overclaim +10 m @ 150 = 1,500.00
#   TEST05: rate overcharge 150 m @ +10/m = 1,500.00
#   TEST08: quantity overclaim +8 m @ 150 = 1,200.00
#   TEST10: rate overcharge 180 m @ +5/m = 900.00
#   TEST12: combined (+10 m & +$5/m on 140 m) -> 150*155 - 140*150 = 23,250 - 21,000 = 2,250.00
#   TEST15: rate overcharge 115 m @ +10/m = 1,150.00
# Total variance = 1,500 + 1,500 + 1,200 + 900 + 2,250 + 1,150 = 8,500.00
# Total attested depth = 2,434 m -> 2,434 * 150 = 365,100.00
# Total invoiced = 365,100 + 8,500 = 373,600.00
SA_DRILLING_HOLES: tuple[BenchmarkDrillhole, ...] = (
    BenchmarkDrillhole(
        "SA-DH-001",
        "TEST01",
        "Target Alpha",
        Decimal(165),
        Decimal(165),
        Decimal("150.00"),
        Decimal(165),
        True,
        "2026-09-01T00:00:00Z",
    ),
    BenchmarkDrillhole(
        "SA-DH-002",
        "TEST02",
        "Target Alpha",
        Decimal(140),
        Decimal(150),
        Decimal("150.00"),
        Decimal(140),
        True,
        "2026-09-02T00:00:00Z",
        "Quantity overclaim (+10 m)",
    ),
    BenchmarkDrillhole(
        "SA-DH-003",
        "TEST03",
        "Target Alpha",
        Decimal(155),
        Decimal(155),
        Decimal("150.00"),
        Decimal(155),
        True,
        "2026-09-03T00:00:00Z",
    ),
    BenchmarkDrillhole(
        "SA-DH-004",
        "TEST04",
        "Target Beta",
        Decimal(170),
        Decimal(170),
        Decimal("150.00"),
        Decimal(170),
        True,
        "2026-09-04T00:00:00Z",
    ),
    BenchmarkDrillhole(
        "SA-DH-005",
        "TEST05",
        "Target Beta",
        Decimal(150),
        Decimal(150),
        Decimal("160.00"),
        Decimal(150),
        True,
        "2026-09-05T00:00:00Z",
        "Rate deviation (+USD 10/m)",
    ),
    BenchmarkDrillhole(
        "SA-DH-006",
        "TEST06",
        "Target Beta",
        Decimal(160),
        Decimal(160),
        Decimal("150.00"),
        Decimal(160),
        True,
        "2026-09-06T00:00:00Z",
    ),
    BenchmarkDrillhole(
        "SA-DH-007",
        "TEST07",
        "Target Gamma",
        Decimal(145),
        Decimal(145),
        Decimal("150.00"),
        Decimal(145),
        True,
        "2026-09-07T00:00:00Z",
    ),
    BenchmarkDrillhole(
        "SA-DH-008",
        "TEST08",
        "Target Gamma",
        Decimal(135),
        Decimal(143),
        Decimal("150.00"),
        Decimal(135),
        True,
        "2026-09-08T00:00:00Z",
        "Quantity overclaim (+8 m)",
    ),
    BenchmarkDrillhole(
        "SA-DH-009",
        "TEST09",
        "Target Gamma",
        Decimal(160),
        Decimal(160),
        Decimal("150.00"),
        Decimal(160),
        True,
        "2026-09-09T00:00:00Z",
    ),
    BenchmarkDrillhole(
        "SA-DH-010",
        "TEST10",
        "Target Delta",
        Decimal(180),
        Decimal(180),
        Decimal("155.00"),
        Decimal(180),
        True,
        "2026-09-10T00:00:00Z",
        "Rate deviation (+USD 5/m)",
    ),
    BenchmarkDrillhole(
        "SA-DH-011",
        "TEST11",
        "Target Delta",
        Decimal(150),
        Decimal(150),
        Decimal("150.00"),
        Decimal(150),
        True,
        "2026-09-11T00:00:00Z",
    ),
    BenchmarkDrillhole(
        "SA-DH-012",
        "TEST12",
        "Target Delta",
        Decimal(140),
        Decimal(150),
        Decimal("155.00"),
        Decimal(140),
        True,
        "2026-09-12T00:00:00Z",
        "Combined quantity (+10 m) and rate (+USD 5/m)",
    ),
    BenchmarkDrillhole(
        "SA-DH-013",
        "TEST13",
        "Target Echo",
        Decimal(159),
        Decimal(159),
        Decimal("150.00"),
        Decimal(159),
        False,
        "2026-09-13T00:00:00Z",
        "Initially missing evidence (supplied before Round 2)",
    ),
    BenchmarkDrillhole(
        "SA-DH-014",
        "TEST14",
        "Target Echo",
        Decimal(155),
        Decimal(155),
        Decimal("150.00"),
        Decimal(155),
        True,
        "2026-09-14T00:00:00Z",
    ),
    BenchmarkDrillhole(
        "SA-DH-015",
        "TEST15",
        "Target Echo",
        Decimal(115),
        Decimal(115),
        Decimal("160.00"),
        Decimal(115),
        True,
        "2026-09-15T00:00:00Z",
        "Rate deviation (+USD 10/m)",
    ),
    BenchmarkDrillhole(
        "SA-DH-016",
        "TEST16",
        "Target Echo",
        Decimal(155),
        Decimal(155),
        Decimal("150.00"),
        Decimal(155),
        True,
        "2026-09-16T00:00:00Z",
    ),
)

EXPECTED_TOTAL_DEPTH_M = Decimal(2434)
EXPECTED_ROUND1 = {
    "invoiced": Decimal("373600.00"),
    "supported": Decimal("341250.00"),
    "unverified": Decimal("23850.00"),
    "variance": Decimal("8500.00"),
}
EXPECTED_ROUND2 = {
    "invoiced": Decimal("373600.00"),
    "supported": Decimal("365100.00"),
    "unverified": Decimal("0.00"),
    "variance": Decimal("8500.00"),
}
EXPECTED_APPROVALS = {
    "approved": Decimal("365100.00"),
    "outside_approval": Decimal("8500.00"),
    "full_lines": 10,
    "partial_lines": 6,
}

# Sanity guard at import time so fixture math stays honest.
assert (
    sum((h.recorded_max_depth_m for h in SA_DRILLING_HOLES), Decimal(0))
    == EXPECTED_TOTAL_DEPTH_M
)
assert (
    sum((h.invoiced_amount for h in SA_DRILLING_HOLES), Decimal(0))
    == EXPECTED_ROUND1["invoiced"]
)
assert (
    sum((h.supported_round2 for h in SA_DRILLING_HOLES), Decimal(0))
    == EXPECTED_ROUND2["supported"]
)
