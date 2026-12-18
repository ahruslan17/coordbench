"""Boundary tests S10 -> S28 (constant folding checks)."""
import knob


def check(src):
    return [(d.code, d.line, d.col) for d in knob.Interpreter().check(src) if d.severity == "error"]


def test_remainder_by_zero():
    assert check("1 % 0") == [("DIV_ZERO", 1, 3)]


def test_overflow_at_operator():
    assert check("-9223372036854775807 - 2") == [("OVERFLOW", 1, 22)]
    assert check("(-9223372036854775807 - 1) / -1") == [("OVERFLOW", 1, 28)]


def test_parenthesised_subexpressions():
    assert check("(2 + 3) / (1 - 1)") == [("DIV_ZERO", 1, 9)]


def test_literal_overflow_and_min_value():
    assert check("9223372036854775808") == [("OVERFLOW", 1, 1)]
    assert knob.Interpreter().run("-9223372036854775807 - 1").value == -2 ** 63
    assert check("(-9223372036854775807 - 1) % -1") == []


def test_names_are_not_constant():
    assert check("let z = 0\n1 / z") == []
    res = knob.Interpreter().run("let z = 0\n1 / z")
    assert [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"] == [("DIV_ZERO", 2, 3)]


def test_static_error_prevents_run():
    res = knob.Interpreter().run('print("x")\n1 / 0')
    assert res.output == []
