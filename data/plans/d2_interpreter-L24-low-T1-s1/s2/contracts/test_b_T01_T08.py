"""Boundary tests b_T01_T08: functions."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_defaults_and_named():
    run = cellar.Interpreter().run
    assert run("fun f(a, b = a * 2) { a + b }\nf(3)").value == 9
    assert run("fun f(a, b = 1) { a - b }\nf(5, b = 2)").value == 3


def test_recursion_and_return():
    src = "fun fact(n) {\n  if n <= 1 { return 1 }\n  n * fact(n - 1)\n}\nfact(10)"
    assert cellar.Interpreter().run(src).value == 3628800


def test_arity_error_at_paren():
    res = cellar.Interpreter().run("fun f(a) { a }\nf(1, 2)")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["ARITY"]
    assert (errs[0].line, errs[0].col) == (2, 2)


def test_unknown_named_parameter_is_arity():
    res = cellar.Interpreter().run("fun f(a) { a }\nf(1, z = 2)")
    assert [d.code for d in errors(res.diagnostics)] == ["ARITY"]


def test_return_outside_function_is_syntax():
    errs = errors(cellar.Interpreter().check("return 1"))
    assert [d.code for d in errs] == ["SYNTAX"]


def test_printed_form():
    res = cellar.Interpreter().run("fun f() { 1 }\nprint(f)")
    assert res.output == ["<fn f>"]


def test_argument_order_left_to_right():
    res = cellar.Interpreter().run("fun f(a, b) { 0 }\nf(print(1), print(2))")
    assert res.output[:1] == ["1"]


def test_deep_recursion_is_depth_limit():
    res = cellar.Interpreter().run("fun f(n) { f(n + 1) }\nf(0)")
    assert [d.code for d in errors(res.diagnostics)] == ["DEPTH_LIMIT"]
