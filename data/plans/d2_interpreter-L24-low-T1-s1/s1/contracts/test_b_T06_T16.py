"""Boundary tests b_T06_T16: static typing of lists."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_bare_list_annotation_accepts_mixed():
    res = cellar.Interpreter().run('const xs: List = [1, "a"]\nlen(xs)')
    assert res.value == 2


def test_list_to_int_annotation():
    errs = errors(cellar.Interpreter().check("const n: Int = [1]"))
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 16)


def test_list_plus_int_static():
    errs = errors(cellar.Interpreter().check("const xs = [1]\nxs + 1"))
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (2, 4)


def test_len_is_int():
    res = cellar.Interpreter().run("const n: Int = len([1, 2])\nn")
    assert res.value == 2
