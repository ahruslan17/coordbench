"""Boundary tests b_T12_T14: fmt uses round_half_up."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_fmt_rounding_and_grouping():
    run = cellar.Interpreter().run
    assert run("fmt(1234567, 2)").value == "1'234'567.00"
    assert run("fmt(1234.565, 2)").value == "1'234.57"
    assert run("fmt(-0.004, 2)").value == "0.00"
    assert run("fmt(-999.5, 0)").value == "-1'000"
    assert run("fmt(12, 0)").value == "12"


def test_fmt_negative_places_is_arg_at_name():
    res = cellar.Interpreter().run("const p = 0 - 1\nprint(p)\n fmt(1, p)")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["ARG"]
    assert (errs[0].line, errs[0].col) == (3, 2)
