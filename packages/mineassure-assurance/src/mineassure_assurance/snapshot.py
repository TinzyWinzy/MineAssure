"""Portable JSON snapshots of an assurance graph.

The codec is type driven. Nodes are decoded from their declared dataclass
fields, so adding an entity to the ontology does not require a new serializer.
Value objects and enums carry explicit markers, which keeps the format stable
across languages and implementations.
"""

from __future__ import annotations

import dataclasses
import types
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Union, get_args, get_origin, get_type_hints

from mineassure_assurance import entities
from mineassure_assurance.entities import Node
from mineassure_assurance.graph import AssuranceGraph
from mineassure_assurance.primitives import DateInterval, Money, Quantity, Rate

FORMAT = "mineassure.assurance.graph"
VERSION = 1


class SnapshotError(ValueError):
    """Raised when a snapshot cannot be decoded without ambiguity."""


NODE_TYPES: dict[str, type[Node]] = {
    value.__name__: value
    for value in vars(entities).values()
    if isinstance(value, type)
    and dataclasses.is_dataclass(value)
    and hasattr(value, "id")
}

ENUM_TYPES: dict[str, type[StrEnum]] = {
    value.__name__: value
    for value in vars(entities).values()
    if isinstance(value, type) and issubclass(value, StrEnum) and value is not StrEnum
}

VALUE_TYPES: dict[str, type] = {
    "Money": Money,
    "Rate": Rate,
    "Quantity": Quantity,
    "DateInterval": DateInterval,
}


def _encode(value: object) -> object:
    if value is None:
        return None
    if isinstance(value, StrEnum):
        return {"$enum": type(value).__name__, "value": value.value}
    if isinstance(value, Decimal):
        return {"$decimal": str(value)}
    if isinstance(value, datetime):
        return {"$datetime": value.isoformat()}
    if isinstance(value, date):
        return {"$date": value.isoformat()}
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            "$type": type(value).__name__,
            "fields": {
                field.name: _encode(getattr(value, field.name))
                for field in dataclasses.fields(value)
            },
        }
    if isinstance(value, (tuple, list)):
        return [_encode(item) for item in value]
    if isinstance(value, (str, int, float, bool)):
        return value
    raise SnapshotError(f"cannot encode {type(value).__name__}")


def encode_graph(graph: AssuranceGraph) -> dict[str, object]:
    return {
        "format": FORMAT,
        "version": VERSION,
        "nodes": [
            {
                "type": type(node).__name__,
                "fields": {
                    field.name: _encode(getattr(node, field.name))
                    for field in dataclasses.fields(node)
                },
            }
            for node in graph
        ],
    }


def _decode_node(cls: type, payload: dict[str, object]) -> object:
    hints = get_type_hints(cls)
    unknown = set(payload) - set(hints)
    if unknown:
        raise SnapshotError(f"{cls.__name__} has unknown fields {sorted(unknown)}")
    missing = set(hints) - set(payload)
    if missing:
        raise SnapshotError(f"{cls.__name__} is missing fields {sorted(missing)}")
    return cls(**{name: _decode(raw, hints[name]) for name, raw in payload.items()})


def _decode(raw: object, hint: object) -> object:
    if raw is None:
        return None
    origin = get_origin(hint)
    if origin in (Union, types.UnionType):
        options = tuple(arg for arg in get_args(hint) if arg is not type(None))
        if len(options) == 1:
            return _decode(raw, options[0])
        for option in options:
            try:
                return _decode(raw, option)
            except (SnapshotError, TypeError, ValueError):
                continue
        raise SnapshotError(f"cannot decode {raw!r} as {hint}")
    if isinstance(raw, dict) and "$type" in raw:
        name = raw["$type"]
        if name not in VALUE_TYPES:
            raise SnapshotError(f"unknown value type {name}")
        fields = raw.get("fields")
        if not isinstance(fields, dict):
            raise SnapshotError(f"value type {name} has no fields")
        return _decode_node(VALUE_TYPES[name], fields)
    if isinstance(raw, dict) and "$enum" in raw:
        name = raw["$enum"]
        if name not in ENUM_TYPES:
            raise SnapshotError(f"unknown enum {name}")
        return ENUM_TYPES[name](raw["value"])
    if isinstance(raw, dict) and "$decimal" in raw:
        return Decimal(str(raw["$decimal"]))
    if isinstance(raw, dict) and "$datetime" in raw:
        return datetime.fromisoformat(str(raw["$datetime"]))
    if isinstance(raw, dict) and "$date" in raw:
        return date.fromisoformat(str(raw["$date"]))
    if isinstance(hint, type) and dataclasses.is_dataclass(hint):
        if not isinstance(raw, dict):
            raise SnapshotError(f"expected an object for {hint.__name__}")
        return _decode_node(hint, raw)
    if hint is Decimal:
        return Decimal(str(raw))
    if hint is datetime:
        return datetime.fromisoformat(str(raw))
    if hint is date:
        return date.fromisoformat(str(raw))
    if hint is str:
        return str(raw)
    if hint is int:
        return int(str(raw))
    if hint is bool:
        return bool(raw)
    if origin in (tuple, list):
        args = get_args(hint)
        item_hint = args[0] if args else object
        return [_decode(item, item_hint) for item in raw]  # type: ignore[union-attr]
    return raw


def decode_graph(payload: dict[str, object]) -> AssuranceGraph:
    if payload.get("format") != FORMAT:
        raise SnapshotError(f"unexpected format {payload.get('format')!r}")
    if payload.get("version") != VERSION:
        raise SnapshotError(f"unsupported version {payload.get('version')!r}")
    raw_nodes = payload.get("nodes")
    if not isinstance(raw_nodes, list):
        raise SnapshotError("nodes must be a list")
    graph = AssuranceGraph()
    for item in raw_nodes:
        if not isinstance(item, dict):
            raise SnapshotError("each node must be an object")
        name = item.get("type")
        fields = item.get("fields")
        if not isinstance(name, str) or name not in NODE_TYPES:
            raise SnapshotError(f"unknown node type {name!r}")
        if not isinstance(fields, dict):
            raise SnapshotError(f"node {name} has no fields")
        graph.add(_decode_node(NODE_TYPES[name], fields))
    return graph
