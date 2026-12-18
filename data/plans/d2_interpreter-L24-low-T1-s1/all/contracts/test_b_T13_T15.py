"""Boundary tests b_T13_T15: sorting dates."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_dates_sorted_chronologically():
    res = cellar.Interpreter().run("sort([@2024-03-01, @2023-12-31, @2024-01-15])")
    assert res.value == [datetime.date(2023, 12, 31), datetime.date(2024, 1, 15), datetime.date(2024, 3, 1)]


def test_dates_mixed_with_numbers_fail():
    res = cellar.Interpreter().run("sort([@2024-03-01, 1])")
    assert [d.code for d in errors(res.diagnostics)] == ["TYPE_MISMATCH"]
