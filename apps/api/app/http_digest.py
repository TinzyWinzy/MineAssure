"""RFC 9530 Digest fields for HTTP response bodies.

A download that carries a digest lets the recipient verify the bytes
arrived unaltered, and lets a stored artifact be matched to the response
that produced it without trusting a filename. ``sha-256`` is the only
algorithm emitted because it is the one already used for artifact hashes
elsewhere in this codebase. The field value syntax is
``sha-256=:base64:``, the structured-field dictionary form from RFC 9530.
"""

from __future__ import annotations

import base64
import hashlib


def digest_fields(body: bytes | str) -> dict[str, str]:
    data = body.encode("utf-8") if isinstance(body, str) else body
    value = (
        "sha-256=:"
        + base64.b64encode(hashlib.sha256(data).digest()).decode("ascii")
        + ":"
    )
    return {"Content-Digest": value, "Repr-Digest": value}
