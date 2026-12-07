"""Generated property tests for the assurance core.

These tests do not check one fixture. They check invariants of the model over
random cases, including partial graphs with dangling references, where the
verifier must report violations instead of raising.
"""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from decimal import Decimal

from mineassure_assurance import AssuranceGraph, DateInterval, Money, verify
from mineassure_assurance.graph import DuplicateNodeError
from mineassure_assurance.snapshot import decode_graph, encode_graph

from test_ontology import baseline

BASE = date(2026, 1, 1)


def _interval(rng: random.Random, start: int, end: int) -> DateInterval:
    first = BASE + timedelta(days=rng.randint(start, end - 1))
    second = first + timedelta(days=rng.randint(1, 30))
    return DateInterval(first, second)


def test_interval_overlap_matches_brute_force() -> None:
    rng = random.Random(7)
    for _ in range(200):
        left = _interval(rng, 0, 30)
        right = _interval(rng, 0, 30)
        brute = any(
            left.contains(BASE + timedelta(days=offset))
            and right.contains(BASE + timedelta(days=offset))
            for offset in range(0, 70)
        )
        assert left.overlaps(right) == brute


def test_interval_covers_matches_brute_force() -> None:
    rng = random.Random(17)
    for _ in range(200):
        outer = _interval(rng, 0, 40)
        inner = _interval(rng, 0, 50)
        brute = all(
            outer.contains(BASE + timedelta(days=offset))
            for offset in range(0, 80)
            if inner.contains(BASE + timedelta(days=offset))
        ) and (inner.end is not None or outer.end is None)
        assert outer.covers(inner) == brute


def test_money_addition_is_commutative_and_associative() -> None:
    rng = random.Random(13)
    for _ in range(200):
        values = [Decimal(rng.randint(-100000, 100000)) / 100 for _ in range(3)]
        left, middle, right = (Money(value, "USD") for value in values)
        assert left + middle == middle + left
        assert (left + middle) + right == left + (middle + right)


def test_random_graph_subsets_round_trip_and_verify_deterministically() -> None:
    rng = random.Random(20261207)
    nodes = list(baseline())
    for _ in range(60):
        chosen = rng.sample(nodes, rng.randint(0, len(nodes)))
        graph = AssuranceGraph()
        for node in chosen:
            try:
                graph.add(node)
            except DuplicateNodeError:
                continue
        restored = decode_graph(json.loads(json.dumps(encode_graph(graph))))
        assert len(restored) == len(graph)
        first = verify(restored)
        second = verify(restored)
        assert first == second
