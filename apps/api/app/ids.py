"""Time-ordered UUIDv7 identifiers (RFC 9562 section 5.7).

A UUIDv4 scatters inserts across the whole B-tree index because every id
is random. UUIDv7 puts a 48-bit Unix millisecond timestamp in the high
bits, so new rows append near the end of the index and page splits stay
local. Within one millisecond a 12-bit counter replaces pure randomness,
so ids created in sequence also sort in sequence. The counter is the
monotonic-random method from RFC 9562 section 6.2.
"""

from __future__ import annotations

import os
import threading
import time
import uuid

_lock = threading.Lock()
_last_ms = -1
_counter = 0


def uuid7() -> uuid.UUID:
    global _last_ms, _counter
    with _lock:
        ms = time.time_ns() // 1_000_000
        if ms > _last_ms:
            _last_ms = ms
            _counter = 0
        else:
            # Same millisecond, or the wall clock stepped backwards: keep
            # ordering monotonic by counting within the current timestamp.
            _counter += 1
            if _counter >= 1 << 12:
                _last_ms += 1
                _counter = 0
            ms = _last_ms
        rand_b = int.from_bytes(os.urandom(8), "big") & ((1 << 62) - 1)
        value = (ms & ((1 << 48) - 1)) << 80
        value |= 0x7 << 76  # version 7
        value |= (_counter & 0xFFF) << 64  # 12-bit rand_a
        value |= 0b10 << 62  # variant 10xx (RFC 9562)
        value |= rand_b
        return uuid.UUID(int=value)


def uuid7_str() -> str:
    return str(uuid7())


def uuid7_timestamp_ms(value: uuid.UUID) -> int:
    """Return the embedded Unix millisecond timestamp of a UUIDv7."""
    if value.version != 7:
        raise ValueError("not a UUIDv7")
    return value.int >> 80
