"""Governed units of measure for pilot assurance.

The engine is unit general. It prices a quantity at a rate in the same
unit, so the policy decision is which units the product accepts. Units
may share a dimension, but no conversion is performed. An invoice in days
against a contract rate in hours stays unverified until a customer
conversion policy is explicitly implemented and tested.
"""

from fastapi import HTTPException

UNIT_DIMENSIONS = {
    "hour": "duration",
    "day": "duration",
    "shift": "duration",
    "tonne": "mass",
    "metre": "length",
    "cubic_metre": "volume",
    "sample": "count",
    "trip": "count",
}

SUPPORTED_UNITS = tuple(UNIT_DIMENSIONS)

UNIT_LABELS = {
    "hour": "hours",
    "day": "days",
    "shift": "shifts",
    "tonne": "tonnes",
    "metre": "metres",
    "cubic_metre": "cubic metres",
    "sample": "samples",
    "trip": "trips",
}


def require_supported_unit(unit: str) -> str:
    if unit not in SUPPORTED_UNITS:
        supported = ", ".join(SUPPORTED_UNITS)
        raise HTTPException(
            422, f"Unsupported unit {unit}. Supported units are {supported}."
        )
    return unit
