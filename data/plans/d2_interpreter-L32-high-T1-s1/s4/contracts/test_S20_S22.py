"""Boundary tests S20 -> S22 (sorting dates)."""
from datetime import date

import knob


def test_sort_dates():
    res = knob.Interpreter().run("sort([@2024-03-01, @2024-01-01])")
    assert res.value == [date(2024, 1, 1), date(2024, 3, 1)]


def test_dates_do_not_mix():
    res = knob.Interpreter().run("sort([@2024-03-01, 1])")
    assert [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"] == [("TYPE_MISMATCH", 1, 1)]
