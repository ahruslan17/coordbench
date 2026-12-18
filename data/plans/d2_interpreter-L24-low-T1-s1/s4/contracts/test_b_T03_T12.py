"""Boundary tests b_T03_T12: math builtins over Int and Dec."""
import pathlib
import sys
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_round_half_up_away_from_zero():
    run = cellar.Interpreter().run
    assert str(run("round(2.345, 2)").value) == "2.35"
    assert str(run("round(-2.345, 2)").value) == "-2.35"
    assert str(run("round(2.5, 0)").value) == "3"
    assert str(run("round(1.2, 3)").value) == "1.200"


def test_min_max_abs():
    run = cellar.Interpreter().run
    assert run("max(3, 5)").value == 5
    assert run("min(1.50, 2.5)").value == Decimal("1.50")
    assert str(run("abs(-1.25)").value) == "1.25"
    assert run("abs(-7)").value == 7


def test_pow_errors_at_name():
    res = cellar.Interpreter().run("const b = 2\nprint(b)\n  pow(b, 0 - 1)")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["ARG"]
    assert (errs[0].line, errs[0].col) == (3, 3)
    res = cellar.Interpreter().run("const b = 2\nprint(b)\npow(b, 64)")
    assert [d.code for d in errors(res.diagnostics)] == ["OVERFLOW"]


def test_mixed_types_type_mismatch():
    res = cellar.Interpreter().run("min(1, 1.5)")
    assert [d.code for d in errors(res.diagnostics)] == ["TYPE_MISMATCH"]
