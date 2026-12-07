"""Supported units of measure for pilot assurance.

The engine is unit general. It prices a quantity at a rate in the same unit,
so the policy decision is which units the product accepts and which document
controls each one requires. Hour is time based hire, tonne is weighed haulage
and metre is drilled depth. Each needs its own source evidence policy before
production use.
"""

from fastapi import HTTPException

SUPPORTED_UNITS = ("hour", "tonne", "metre")

UNIT_LABELS = {"hour": "hours", "tonne": "tonnes", "metre": "metres"}


def require_supported_unit(unit: str) -> str:
    if unit not in SUPPORTED_UNITS:
        supported = ", ".join(SUPPORTED_UNITS)
        raise HTTPException(
            422, f"Unsupported unit {unit}. Supported units are {supported}."
        )
    return unit
