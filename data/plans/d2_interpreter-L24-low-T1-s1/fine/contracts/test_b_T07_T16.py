"""Boundary tests b_T07_T16: typed mut declarations and assignments."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_typed_mut_ok():
    assert cellar.Interpreter().run("mut x: Int = 1\nx = x + 2\nx").value == 3


def test_typed_mut_bad_assignment():
    errs = errors(cellar.Interpreter().check('mut x: Int = 1\nx = "s"\nx'))
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (2, 5)


def test_untyped_mut_may_change_type():
    res = cellar.Interpreter().run('mut x = 1\nx = "s"\nx')
    assert res.value == "s"


def test_const_type_mismatch_and_immutable_both_reported():
    errs = errors(cellar.Interpreter().check("const x: Int = true\nx = 2"))
    assert [d.code for d in errs] == ["TYPE_MISMATCH", "IMMUTABLE"]
