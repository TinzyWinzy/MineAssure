"""RFC 9562 UUIDv7 layout, ordering and monotonicity."""

import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.ids import uuid7, uuid7_str, uuid7_timestamp_ms


def test_layout_sets_version_and_variant():
    value = uuid7()
    assert value.version == 7
    assert value.variant == uuid.RFC_4122


def test_embedded_timestamp_is_current():
    before = time.time_ns() // 1_000_000
    value = uuid7()
    after = time.time_ns() // 1_000_000
    assert before <= uuid7_timestamp_ms(value) <= after


def test_ids_are_monotonic_in_creation_order():
    values = [uuid7() for _ in range(200)]
    assert values == sorted(values)


def test_string_form_is_parseable():
    text = uuid7_str()
    assert uuid.UUID(text).version == 7


def test_concurrent_generation_is_unique():
    with ThreadPoolExecutor(max_workers=8) as pool:
        values = list(pool.map(lambda _: uuid7(), range(2000)))
    assert len(set(values)) == len(values)


def test_timestamp_rejects_uuid4():
    with pytest.raises(ValueError):
        uuid7_timestamp_ms(uuid.uuid4())
