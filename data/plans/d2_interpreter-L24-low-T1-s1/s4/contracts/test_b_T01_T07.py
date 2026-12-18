"""Boundary tests b_T01_T07: mut and IMMUTABLE."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_mut_assignment():
    assert cellar.Interpreter().run("mut x = 1\nx = x + 1\nx").value == 2


def test_assign_in_inner_block_updates_outer():
    assert cellar.Interpreter().run("mut x = 1\nif true { x = 5 }\nx").value == 5


def test_const_assignment_is_immutable_and_blocks_run():
    res = cellar.Interpreter().run('print("before")\nconst x = 1\n  x = 2')
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["IMMUTABLE"]
    assert (errs[0].line, errs[0].col) == (3, 3)
    assert res.output == []
    assert res.value is None


def test_undeclared_assignment_stays_undefined():
    errs = errors(cellar.Interpreter().check("y = 1"))
    assert [d.code for d in errs] == ["UNDEFINED"]


def test_mut_redeclared_in_same_scope():
    errs = errors(cellar.Interpreter().check("mut a = 1\nmut a = 2\na"))
    assert [d.code for d in errs] == ["REDECLARED"]
