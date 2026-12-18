"""Boundary tests b_T01_T21: constant folding checks."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_div_zero_and_mod_zero():
    errs = errors(cellar.Interpreter().check("1 / 0"))
    assert [(d.code, d.line, d.col) for d in errs] == [("DIV_ZERO", 1, 3)]
    errs = errors(cellar.Interpreter().check("print(1)\n7 % (2 - 2)"))
    assert [(d.code, d.line, d.col) for d in errs] == [("DIV_ZERO", 2, 3)]


def test_overflow_at_operator():
    errs = errors(cellar.Interpreter().check("9223372036854775807 + 1"))
    assert [(d.code, d.line, d.col) for d in errs] == [("OVERFLOW", 1, 21)]
    errs = errors(cellar.Interpreter().check("4611686018427387904 * 2"))
    assert [d.code for d in errs] == ["OVERFLOW"]


def test_blocks_run():
    res = cellar.Interpreter().run('print("x")\n1 / 0')
    assert res.output == []
    assert res.value is None


def test_variables_not_folded_runtime_still_fails():
    assert errors(cellar.Interpreter().check("const z = 0\n10 / z")) == []
    res = cellar.Interpreter().run("const z = 0\n10 / z")
    errs = errors(res.diagnostics)
    assert [(d.code, d.line, d.col) for d in errs] == [("DIV_ZERO", 2, 4)]


def test_runtime_semantics_unchanged():
    assert cellar.Interpreter().run("0 - 7 / 2").value == -3
    assert cellar.Interpreter().run("(0 - 7) % 2").value == -1
