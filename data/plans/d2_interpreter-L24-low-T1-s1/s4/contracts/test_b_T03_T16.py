"""Boundary tests b_T03_T16: static typing of Dec expressions."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_dec_annotation_ok():
    res = cellar.Interpreter().run("const d: Dec = 1.5 * 2.0\nd")
    assert str(res.value) == "3.00"


def test_int_initializer_for_dec_annotation():
    errs = errors(cellar.Interpreter().check("const d: Dec = 1"))
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 16)


def test_static_mix_blocks_run():
    res = cellar.Interpreter().run('print("x")\n1 + 1.5')
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (2, 3)
    assert res.output == []


def test_unknown_types_not_reported_statically():
    src = "fun f(a, b) { a + b }\nf(1, 2)"
    assert errors(cellar.Interpreter().check(src)) == []
