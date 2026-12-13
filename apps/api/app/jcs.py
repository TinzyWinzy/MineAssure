"""JSON Canonicalization Scheme (RFC 8785).

Hashing and signing need one byte-exact representation of a JSON value.
Python's ``json.dumps(sort_keys=True)`` is not it: it sorts by code point
instead of UTF-16 code unit, renders floats with ``repr`` instead of the
ECMAScript number algorithm, and ``default=str`` silently turns a
Decimal or a datetime into lossy text. JCS pins all of those choices, so
a JavaScript client with a standard JCS library and this Python code
produce the same bytes for the same document.

Only the I-JSON subset is accepted. Unsupported types raise instead of
being coerced, because a silently changed value changes the hash.
"""

from __future__ import annotations

import math


class JCSError(ValueError):
    """The value is outside the I-JSON subset that RFC 8785 defines."""


_ESCAPES = {
    '"': '\\"',
    "\\": "\\\\",
    "\b": "\\b",
    "\f": "\\f",
    "\n": "\\n",
    "\r": "\\r",
    "\t": "\\t",
}


def _serialize_string(value: str) -> str:
    out = ['"']
    for char in value:
        code = ord(char)
        if 0xD800 <= code <= 0xDFFF:
            raise JCSError("lone surrogate is not valid I-JSON")
        if char in _ESCAPES:
            out.append(_ESCAPES[char])
        elif code < 0x20:
            out.append(f"\\u{code:04x}")
        else:
            out.append(char)
    out.append('"')
    return "".join(out)


def _serialize_number(value: float) -> str:
    """ECMAScript Number::toString(10) for a finite double."""
    if math.isnan(value) or math.isinf(value):
        raise JCSError("NaN and Infinity are not valid JSON")
    if value == 0:
        return "0"
    sign = "-" if value < 0 else ""
    text = repr(abs(value))

    if "e" in text or "E" in text:
        mantissa, exponent_text = text.lower().split("e")
        exponent = int(exponent_text)
    else:
        mantissa, exponent = text, 0

    if "." in mantissa:
        integer_part, fraction = mantissa.split(".")
    else:
        integer_part, fraction = mantissa, ""

    raw_digits = integer_part + fraction
    digits = raw_digits.lstrip("0")
    leading_zeros = len(raw_digits) - len(digits)
    # value = digits * 10 ** (n - k), with the decimal point after n digits.
    n = len(integer_part) + exponent - leading_zeros
    digits = digits.rstrip("0") or "0"
    k = len(digits)

    if k <= n <= 21:
        result = digits + "0" * (n - k)
    elif 0 < n <= 21:
        result = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        result = "0." + "0" * (-n) + digits
    elif k == 1:
        result = digits + "e" + ("+" if n - 1 >= 0 else "-") + str(abs(n - 1))
    else:
        result = (
            digits[0]
            + "."
            + digits[1:]
            + "e"
            + ("+" if n - 1 >= 0 else "-")
            + str(abs(n - 1))
        )
    return sign + result


def _serialize(value) -> str:
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return _serialize_string(value)
    if isinstance(value, int):
        # JSON numbers are doubles. Reject integers that would lose digits
        # instead of hashing a rounded value the caller did not intend.
        as_float = float(value)
        if not math.isfinite(as_float) or int(as_float) != value:
            raise JCSError("integer is not exactly representable as a double")
        return _serialize_number(as_float)
    if isinstance(value, float):
        return _serialize_number(value)
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(_serialize(item) for item in value) + "]"
    if isinstance(value, dict):
        for key in value:
            if not isinstance(key, str):
                raise JCSError("object keys must be strings")
        keys = sorted(value, key=lambda key: key.encode("utf-16-be"))
        return (
            "{"
            + ",".join(
                _serialize_string(key) + ":" + _serialize(value[key]) for key in keys
            )
            + "}"
        )
    raise JCSError(f"unsupported type for JCS: {type(value).__name__}")


def dumps(value) -> str:
    """Return the RFC 8785 canonical JSON text (UTF-8 when encoded)."""
    return _serialize(value)


def canonicalize(value) -> bytes:
    """Return the RFC 8785 canonical UTF-8 bytes."""
    return _serialize(value).encode("utf-8")
