"""Boundary tests b_T04_T16: static typing of logical operators."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_logical_result_is_bool():
    res = cellar.Interpreter().run("const b: Bool = true and not false\nb")
    assert res.value is True


def test_static_non_bool_operand():
    errs = errors(cellar.Interpreter().check("const x = 1 or true"))
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 13)


def test_static_if_condition():
    errs = errors(cellar.Interpreter().check("if 1 + 1 { 2 }"))
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 4)


def test_assign_logical_to_int_annotation():
    errs = errors(cellar.Interpreter().check("const n: Int = not true"))
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
