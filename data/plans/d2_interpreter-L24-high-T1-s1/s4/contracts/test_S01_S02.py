"""Boundary tests S01 (core) -> S02 (Decimal numbers)."""
from decimal import Decimal

import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_dec_value_keeps_scale():
    res = run("1.10 + 2.0")
    assert res.value == Decimal("3.10")
    assert str(res.value) == "3.10"


def test_dec_printed_form_uses_scale():
    res = run("print(3.10, 2.0 * 3.00)")
    assert res.output == ["3.10 6.000"]


def test_dec_comparison_is_numeric():
    assert run("1.50 == 1.5").value is True
    assert run("2.25 > 1.5").value is True


def test_int_dec_mixing_is_type_mismatch_at_operator():
    res = run("1.5 + 1")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 5)
    assert res.value is None


def test_dec_division_not_allowed():
    res = run("1.0 / 2.0")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 5)


def test_unary_minus_on_dec():
    assert run("-2.50").value == Decimal("-2.50")


def test_never_raises_on_odd_numeric_input():
    for src in ["1.", "1..2", "1.2.3", ".5", "1_0.0_5", "9" * 5000 + ".1"]:
        res = run(src)
        assert isinstance(res.diagnostics, list)
