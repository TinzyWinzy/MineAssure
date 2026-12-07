"""Verification of an assurance graph against the invariant set."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from mineassure_assurance.entities import Severity
from mineassure_assurance.graph import AssuranceGraph
from mineassure_assurance.invariants import (
    DEFAULT_INVARIANTS,
    Index,
    Invariant,
    Violation,
    build_index,
)


@dataclass(frozen=True, slots=True)
class Verdict:
    """The complete, ordered result of one verification."""

    violations: tuple[Violation, ...]
    checked: tuple[str, ...]
    node_count: int
    as_of: datetime | None

    @property
    def blocking(self) -> tuple[Violation, ...]:
        return tuple(
            violation
            for violation in self.violations
            if violation.severity == Severity.BLOCKING
        )

    def ok(self) -> bool:
        return not self.blocking

    def by_invariant(self) -> dict[str, tuple[Violation, ...]]:
        grouped: dict[str, list[Violation]] = {}
        for violation in self.violations:
            grouped.setdefault(violation.invariant, []).append(violation)
        return {code: tuple(items) for code, items in grouped.items()}

    def summary(self) -> str:
        if self.ok():
            return (
                f"PASS, {len(self.violations)} advisory, "
                f"{len(self.checked)} invariants over {self.node_count} nodes"
            )
        counts = ", ".join(
            f"{code} x{len(items)}" for code, items in self.by_invariant().items()
        )
        return (
            f"FAIL, {len(self.blocking)} blocking violations, "
            f"{len(self.checked)} invariants over {self.node_count} nodes, {counts}"
        )


def verify(
    graph: AssuranceGraph,
    *,
    as_of: datetime | None = None,
    invariants: tuple[Invariant, ...] | None = None,
) -> Verdict:
    """Check a graph against the invariant set.

    The result is deterministic for a frozen graph. Violations are ordered by
    invariant, subject and message so two runs can be compared byte for byte.
    """

    active = invariants or DEFAULT_INVARIANTS
    index: Index = build_index(graph, as_of)
    seen: dict[tuple[str, tuple[str, ...], str], Violation] = {}
    for invariant in active:
        for violation in invariant.check(graph, index):
            key = (violation.invariant, violation.subject_ids, violation.message)
            seen.setdefault(key, violation)
    ordered = tuple(sorted(seen.values(), key=Violation.sort_key))
    return Verdict(
        violations=ordered,
        checked=tuple(invariant.code for invariant in active),
        node_count=len(graph),
        as_of=as_of,
    )
