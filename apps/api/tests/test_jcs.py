"""RFC 8785 conformance: number table, escaping, key order, rejections."""

import struct
from decimal import Decimal

import pytest

from app.jcs import JCSError, canonicalize, dumps

# Table 1 of RFC 8785 Appendix B: IEEE-754 bit pattern -> canonical text.
# NaN and Infinity rows are excluded here and covered as rejections below.
NUMBER_VECTORS = [
    ("0000000000000000", "0"),
    ("8000000000000000", "0"),  # minus zero serializes as 0
    ("0000000000000001", "5e-324"),
    ("8000000000000001", "-5e-324"),
    ("7fefffffffffffff", "1.7976931348623157e+308"),
    ("ffefffffffffffff", "-1.7976931348623157e+308"),
    ("4340000000000000", "9007199254740992"),
    ("c340000000000000", "-9007199254740992"),
    ("4430000000000000", "295147905179352830000"),
    ("44b52d02c7e14af5", "9.999999999999997e+22"),
    ("44b52d02c7e14af6", "1e+23"),
    ("44b52d02c7e14af7", "1.0000000000000001e+23"),
    ("444b1ae4d6e2ef4e", "999999999999999700000"),
    ("444b1ae4d6e2ef4f", "999999999999999900000"),
    ("444b1ae4d6e2ef50", "1e+21"),
    ("3eb0c6f7a0b5ed8c", "9.999999999999997e-7"),
    ("3eb0c6f7a0b5ed8d", "0.000001"),
    ("41b3de4355555553", "333333333.3333332"),
    ("41b3de4355555554", "333333333.33333325"),
    ("41b3de4355555555", "333333333.3333333"),
    ("41b3de4355555556", "333333333.3333334"),
    ("41b3de4355555557", "333333333.33333343"),
    ("becbf647612f3696", "-0.0000033333333333333333"),
    ("43143ff3c1cb0959", "1424953923781206.2"),
]


@pytest.mark.parametrize("bits,expected", NUMBER_VECTORS)
def test_rfc8785_number_serialization(bits, expected):
    value = struct.unpack(">d", bytes.fromhex(bits))[0]
    assert dumps(value) == expected


def test_rfc8785_number_and_literal_object():
    value = {
        "numbers": [333333333.33333329, 1e30, 4.50, 2e-3, 1e-27],
        "literals": [None, True, False],
    }
    assert dumps(value) == (
        '{"literals":[null,true,false],'
        '"numbers":[333333333.3333333,1e+30,4.5,0.002,1e-27]}'
    )


def test_string_escaping_follows_ecmascript():
    assert dumps('a"b\\c') == '"a\\"b\\\\c"'
    assert dumps("line\nbreak") == '"line\\nbreak"'
    assert dumps("\x0f") == '"\\u000f"'
    # Non-ASCII is emitted literally, not as \\u escapes.
    assert dumps("€") == '"€"'
    # U+2028 is valid JSON content and is not escaped.
    assert dumps("\u2028") == '"\u2028"'


def test_keys_sort_by_utf16_code_units_not_code_points():
    value = {"\ufb33": 1, "\U0001f600": 2}
    # The emoji starts with a high surrogate (0xD83D), which sorts before
    # U+FB33 in UTF-16 even though its code point (0x1F600) is larger.
    assert dumps(value) == '{"\U0001f600":2,"\ufb33":1}'


def test_integers_that_do_not_round_trip_are_rejected():
    assert dumps(5) == "5"
    assert dumps(2**53) == "9007199254740992"
    with pytest.raises(JCSError):
        dumps(2**53 + 1)


def test_nan_and_infinity_are_rejected():
    with pytest.raises(JCSError):
        dumps(float("nan"))
    with pytest.raises(JCSError):
        dumps(float("inf"))


def test_non_ijson_types_are_rejected_not_coerced():
    with pytest.raises(JCSError):
        dumps(Decimal("1.10"))
    with pytest.raises(JCSError):
        dumps({1: "non-string key"})
    with pytest.raises(JCSError):
        dumps(b"bytes")


def test_lone_surrogate_is_rejected():
    with pytest.raises(JCSError):
        dumps("\ud800")


def test_canonicalize_returns_utf8_bytes():
    assert canonicalize({"b": 1, "a": "€"}) == b'{"a":"\xe2\x82\xac","b":1}'
