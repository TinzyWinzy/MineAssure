"""Machine readable description of the assurance ontology.

The document is generated from the Python types, never hand maintained, so it
cannot drift from the executable specification.
"""

from __future__ import annotations

import dataclasses
from typing import get_type_hints

from mineassure_assurance.invariants import DEFAULT_INVARIANTS
from mineassure_assurance.primitives import DateInterval, Money, Quantity, Rate
from mineassure_assurance.snapshot import ENUM_TYPES, NODE_TYPES

FORMAT = "mineassure.assurance.ontology"
VERSION = 1


def _type_name(hint: object) -> str:
    if isinstance(hint, type):
        return hint.__name__
    text = str(hint)
    for prefix in (
        "mineassure_assurance.entities.",
        "mineassure_assurance.primitives.",
    ):
        text = text.replace(prefix, "")
    return text


def _fields(cls: type) -> list[dict[str, str]]:
    hints = get_type_hints(cls)
    return [
        {"name": field.name, "type": _type_name(hints[field.name])}
        for field in dataclasses.fields(cls)
    ]


def ontology_document() -> dict[str, object]:
    return {
        "format": FORMAT,
        "version": VERSION,
        "nodes": [
            {"name": cls.__name__, "fields": _fields(cls)}
            for cls in sorted(NODE_TYPES.values(), key=lambda item: item.__name__)
        ],
        "value_objects": [
            {"name": cls.__name__, "fields": _fields(cls)}
            for cls in (DateInterval, Money, Quantity, Rate)
        ],
        "enumerations": {
            name: [member.value for member in cls]
            for name, cls in sorted(ENUM_TYPES.items())
        },
        "invariants": [
            {
                "code": invariant.code,
                "title": invariant.title,
                "severity": invariant.severity.value,
            }
            for invariant in DEFAULT_INVARIANTS
        ],
    }
