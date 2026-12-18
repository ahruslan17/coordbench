"""Boundary tests b_T07_T22: inputs are read-only globals."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_input_is_readable():
    assert cellar.Interpreter().run("n + 1", inputs={"n": 41}).value == 42


def test_assign_to_input_is_immutable():
    res = cellar.Interpreter().run("print(1)\n  x = 1", inputs={"x": 2})
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["IMMUTABLE"]
    assert (errs[0].line, errs[0].col) == (2, 3)
    assert res.output == []


def test_inputs_not_unused():
    res = cellar.Interpreter().run("1", inputs={"unused_in": 5})
    assert [d for d in res.diagnostics if d.code == "UNUSED_VAR"] == []


def test_bool_input_is_bool():
    res = cellar.Interpreter().run("if flag { 1 } else { 2 }", inputs={"flag": True})
    assert res.value == 1
