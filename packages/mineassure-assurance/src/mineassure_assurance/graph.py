"""The immutable assurance graph.

Nodes are held by exact type and stable identity. The graph never mutates a
node in place. A new fact is a new node, and supersession is an explicit edge.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any, TypeVar, cast

from mineassure_assurance.entities import Node


class DuplicateNodeError(ValueError):
    """Raised when a node identity is reused inside one graph."""


class UnknownNodeError(KeyError):
    """Raised when a required node is absent."""


NodeT = TypeVar("NodeT", bound=Node)


class AssuranceGraph:
    """A typed, append only collection of assurance nodes."""

    def __init__(self) -> None:
        self._nodes: dict[type[Any], dict[str, Any]] = {}

    def add(self, node: NodeT) -> NodeT:
        bucket = self._nodes.setdefault(type(node), {})
        if node.id in bucket:
            raise DuplicateNodeError(f"{type(node).__name__} {node.id} already exists")
        bucket[node.id] = node
        return node

    def extend(self, *nodes: NodeT) -> None:
        for node in nodes:
            self.add(node)

    def get(self, cls: type[NodeT], node_id: str) -> NodeT | None:
        return cast(NodeT | None, self._nodes.get(cls, {}).get(node_id))

    def require(self, cls: type[NodeT], node_id: str) -> NodeT:
        found = self.get(cls, node_id)
        if found is None:
            raise UnknownNodeError(f"{cls.__name__} {node_id} is not in the graph")
        return found

    def all(self, cls: type[NodeT]) -> tuple[NodeT, ...]:
        bucket = self._nodes.get(cls, {})
        return tuple(cast(NodeT, bucket[key]) for key in sorted(bucket))

    def of(self, cls: type[NodeT]) -> tuple[NodeT, ...]:
        return self.all(cls)

    def types(self) -> tuple[type[Any], ...]:
        return tuple(sorted(self._nodes, key=lambda item: item.__name__))

    def __iter__(self) -> Iterator[Node]:
        for cls in self.types():
            for node_id in sorted(self._nodes[cls]):
                yield cast(Node, self._nodes[cls][node_id])

    def __len__(self) -> int:
        return sum(len(bucket) for bucket in self._nodes.values())
