"""Boundary tests S02 (decimal) -> S09 (static types)."""
from decimal import Decimal

import tally


def check(src):
    return [d for d in tally.Interpreter().check(src) if d.severity == "error"]


def test_dec_annotation_accepts_dec():
    res = tally.Interpreter().run("let d: Dec = 1.5\nd")
    assert res.value == Decimal("1.5")


def test_int_is_not_dec():
    errs = check("let d: Dec = 1")
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 14)


def test_dec_is_not_int():
    errs = check("let n: Int = 2.0")
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 14)


def test_mixed_arithmetic_reported_statically_at_operator():
    errs = check("1.5 + 1")
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 5)


def test_dec_division_reported_statically():
    errs = check("let a = 1.0\nlet b = 2.0\na / b")
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (3, 3)


def test_check_does_not_execute():
    diags = tally.Interpreter().check('print("x")\n1.5 + 1')
    assert [d.code for d in diags if d.severity == "error"] == ["TYPE_MISMATCH"]
