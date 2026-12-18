"""Boundary tests S02 -> S10 (Dec in static types)."""
from decimal import Decimal

import knob


def check(src):
    return [(d.code, d.line, d.col) for d in knob.Interpreter().check(src) if d.severity == "error"]


def test_dec_annotation():
    assert knob.Interpreter().run("let d: Dec = 1.5\nd").value == Decimal("1.5")


def test_int_does_not_match_dec():
    assert check("let d: Dec = 1") == [("TYPE_MISMATCH", 1, 14)]
    assert check("let x: Int = 1.0") == [("TYPE_MISMATCH", 1, 14)]


def test_static_dec_division():
    assert check("let x = 1.5\nlet y = 2.5\nx / y") == [("TYPE_MISMATCH", 3, 3)]


def test_mixed_arithmetic_is_dec():
    assert check("let i: Int = 2\nlet d: Dec = i * 1.5\nd") == []
