"""Boundary tests b_T01_T03: Dec values through the core evaluator."""
import pathlib
import sys
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_scale_rules():
    assert cellar.Interpreter().run("1.50 + 2.5").value == Decimal("4.00")
    assert str(cellar.Interpreter().run("1.5 * 2.25").value) == "3.375"
    assert str(cellar.Interpreter().run("2.0 - 0.75").value) == "1.25"


def test_printed_form_keeps_scale():
    res = cellar.Interpreter().run("print(3.10, -0.50)")
    assert res.output == ["3.10 -0.50"]


def test_numeric_comparison():
    assert cellar.Interpreter().run("2.0 == 2.00").value is True
    assert cellar.Interpreter().run("1.5 < 2.25").value is True


def test_mixing_int_and_dec_is_type_mismatch():
    res = cellar.Interpreter().run("const a = 1\nconst b = 1.5\nprint(a, b)\na + b")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert res.value is None


def test_dec_division_not_allowed():
    res = cellar.Interpreter().run("const a = 1.5\nconst b = 0.5\nprint(a, b)\na / b")
    assert [d.code for d in errors(res.diagnostics)] == ["TYPE_MISMATCH"]


def test_python_value_is_decimal():
    v = cellar.Interpreter().run("1_000.25").value
    assert isinstance(v, Decimal) and v == Decimal("1000.25")
