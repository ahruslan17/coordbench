"""Boundary tests S01 -> S02 (Decimal numbers on the core)."""
from decimal import Decimal

import knob


def run(src):
    return knob.Interpreter().run(src)


def errors(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_int_is_promoted_to_dec():
    res = run("1 + 0.50")
    assert errors(res) == []
    assert res.value == Decimal("1.50")
    assert str(res.value) == "1.50"


def test_printed_form_keeps_scale():
    assert run("print(3.10, 2.0 * 3.00)").output == ["3.10 6.000"]


def test_dec_division_is_type_mismatch_at_operator():
    res = run("let a = 1.5\nlet b = 0.5\na / b")
    assert errors(res) == [("TYPE_MISMATCH", 3, 3)]
    assert res.value is None


def test_numeric_comparisons():
    assert run("1 < 1.5").value is True
    assert run("1.50 == 1.5").value is True
    assert run("2 == 2.0").value is True


def test_int_overflow_unchanged_next_to_dec():
    res = run("let m = 9223372036854775807\nlet d = 1.0\nprint(d)\nm + 1")
    assert errors(res) == [("OVERFLOW", 4, 3)]
    assert res.output == ["1.0"]
