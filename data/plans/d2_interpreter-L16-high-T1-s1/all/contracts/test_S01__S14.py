"""Boundary tests S01 (core) -> S14 (Constant folding checks)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def check(src):
    return tally.Interpreter().check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_div_zero_at_operator():
    assert errs(check("1 / 0")) == [("DIV_ZERO", 1, 3)]
    assert errs(check("5 % (3 - 3)")) == [("DIV_ZERO", 1, 3)]


def test_overflow_at_operator():
    assert errs(check("9223372036854775807 + 1")) == [("OVERFLOW", 1, 21)]


def test_min_int_is_fine():
    assert errs(check("-9223372036854775807 - 1")) == []


def test_no_cascade_and_multiple():
    assert errs(check("(1 / 0) + 1")) == [("DIV_ZERO", 1, 4)]
    assert errs(check("1 / 0\n2 % 0")) == [("DIV_ZERO", 1, 3), ("DIV_ZERO", 2, 3)]


def test_inside_function_body_and_non_constant():
    assert errs(check("fn f() { 1 / 0 }")) == [("DIV_ZERO", 1, 12)]
    assert errs(check("let z = 0\n10 / z")) == []


def test_runtime_matches():
    r = tally.Interpreter().run("let z = 0\n10 / z")
    assert errs(r.diagnostics) == [("DIV_ZERO", 2, 4)]
