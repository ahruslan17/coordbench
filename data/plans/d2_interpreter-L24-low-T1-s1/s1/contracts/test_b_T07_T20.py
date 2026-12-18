"""Boundary tests b_T07_T20: UNUSED_VAR and UNREACHABLE warnings."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def warnings(diags):
    return [d for d in diags if d.severity == "warning"]


def test_unused_const_and_mut():
    diags = cellar.Interpreter().check("const a = 1\nmut b = 2\nb = 3\nprint(0)")
    w = warnings(diags)
    assert [d.code for d in w] == ["UNUSED_VAR", "UNUSED_VAR"]
    assert [(d.line, d.col) for d in w] == [(1, 7), (2, 5)]


def test_underscore_and_read_names_exempt():
    diags = cellar.Interpreter().check("const _a = 1\nconst b = 2\nprint(b)")
    assert warnings(diags) == []


def test_unreachable_after_return():
    src = "fun f() {\n    return 1\n    print(2)\n    print(3)\n}\nf()"
    w = warnings(cellar.Interpreter().check(src))
    assert [d.code for d in w] == ["UNREACHABLE"]
    assert (w[0].line, w[0].col) == (3, 5)


def test_warnings_kept_with_runtime_error():
    res = cellar.Interpreter().run("const u = 1\nfun f(x) { 1 / x }\nf(0)")
    assert [d.code for d in res.diagnostics] == ["UNUSED_VAR", "DIV_ZERO"]
    assert res.value is None
