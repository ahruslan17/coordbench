"""Boundary tests b_T13_T16: static typing of dates."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_date_annotation():
    res = cellar.Interpreter().run("const d: Date = add_days(@2024-01-01, 1)\nd")
    assert res.value == datetime.date(2024, 1, 2)


def test_date_into_int_annotation():
    errs = errors(cellar.Interpreter().check("const n: Int = @2024-01-01"))
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 16)


def test_date_arithmetic_static():
    errs = errors(cellar.Interpreter().check("const d = @2024-01-01\nd + 1"))
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (2, 3)


def test_weekday_is_int():
    assert cellar.Interpreter().run("const w: Int = weekday(@2024-03-01)\nw").value == 5
