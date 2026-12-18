"""Boundary tests b_T01_T13: dates."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_literal_and_functions():
    run = cellar.Interpreter().run
    assert run("@2024-03-01").value == datetime.date(2024, 3, 1)
    assert run("add_days(@2024-12-31, 1)").value == datetime.date(2025, 1, 1)
    assert run("diff_days(@2024-03-01, @2024-02-01)").value == 29
    assert run("weekday(@2024-03-03)").value == 7


def test_invalid_date_is_syntax_at_at_sign():
    errs = errors(cellar.Interpreter().check("const d = @2023-02-29"))
    assert [d.code for d in errs] == ["SYNTAX"]
    assert (errs[0].line, errs[0].col) == (1, 11)


def test_comparison_and_print():
    res = cellar.Interpreter().run("print(@2024-01-02, [@2024-01-02])\n@2024-01-01 < @2024-01-02")
    assert res.output == ["2024-01-02 [2024-01-02]"]
    assert res.value is True
