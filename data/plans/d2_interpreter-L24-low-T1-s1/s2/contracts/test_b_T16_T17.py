"""Boundary tests b_T16_T17: generic annotations."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_generic_ok():
    run = cellar.Interpreter().run
    assert run("const xs: List[Int] = [1, 2]\nlen(xs)").value == 2
    assert run("const ys: List[List[Int]] = [[1], [2, 3]]\nlen(ys)").value == 2
    assert run("const e: List[Str] = []\nlen(e)").value == 0


def test_first_offending_element():
    errs = errors(cellar.Interpreter().check("const xs: List[Int] = [1, true]"))
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 27)


def test_nested_first_offending_element():
    errs = errors(cellar.Interpreter().check('const ys: List[List[Int]] = [[1], [2, "x", true]]'))
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 39)


def test_rec_generic():
    assert errors(cellar.Interpreter().check("const r: Rec[Int] = {| a: 1, b: 2 |}\nr")) == []
    errs = errors(cellar.Interpreter().check('const r: Rec[Int] = {| a: 1, b: "s" |}\nr'))
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
