"""Boundary tests S02 -> S22 (sorting numbers)."""
from decimal import Decimal

import knob


def run(src):
    return knob.Interpreter().run(src)


def errors(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_int_and_dec_sort_together():
    assert run("sort([2, 1.5, 1])").value == [1, Decimal("1.5"), 2]


def test_invalid_mixes():
    assert errors(run('sort([1, "a"])')) == [("TYPE_MISMATCH", 1, 1)]
    assert errors(run("sort([true])")) == [("TYPE_MISMATCH", 1, 1)]


def test_strings_by_code_points():
    assert run('sort(["b", "B", "a"])').value == ["B", "a", "b"]
