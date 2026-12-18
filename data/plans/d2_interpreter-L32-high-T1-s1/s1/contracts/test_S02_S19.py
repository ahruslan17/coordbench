"""Boundary tests S02 -> S19 (math functions)."""
from decimal import Decimal

import knob


def run(src):
    return knob.Interpreter().run(src)


def errors(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_round_half_up_and_scale():
    assert str(run("round(2.5, 0)").value) == "3"
    assert run("round(-2.345, 2)").value == Decimal("-2.35")
    assert str(run("round(1.2, 3)").value) == "1.200"


def test_pow_errors():
    assert errors(run("pow(2, -1)")) == [("ARG", 1, 1)]
    assert errors(run("pow(2, 63)")) == [("OVERFLOW", 1, 1)]
    assert run("pow(2, 62)").value == 2 ** 62


def test_abs_overflow_and_dec():
    assert errors(run("abs(-9223372036854775807 - 1)")) == [("OVERFLOW", 1, 1)]
    assert str(run("abs(-1.50)").value) == "1.50"


def test_min_max_same_type():
    assert errors(run("min(1, 2.0)")) == [("TYPE_MISMATCH", 1, 1)]
    assert run("max(1.5, 2.25)").value == Decimal("2.25")


def test_round_argument_errors():
    assert errors(run("round(5, 1)")) == [("TYPE_MISMATCH", 1, 1)]
    assert errors(run("round(1.5, -1)")) == [("ARG", 1, 1)]
