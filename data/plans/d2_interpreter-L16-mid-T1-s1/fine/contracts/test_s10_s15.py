"""Boundary tests s10_lambdas -> s15_tracing."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import cellar  # noqa: E402


def run(src, **kw):
    return cellar.Interpreter(kw.pop("files", None)).run(src, **kw)


def test_simple_trace():
    res = run("fun f(a) { a + 1 }\nf(2)", trace=True)
    assert res.value == 3
    assert res.trace == ["call f(2)", "return f -> 3"]


def test_trace_off_by_default():
    assert run("fun f(a) { a + 1 }\nf(2)").trace == []


def test_lambda_called_from_builtin_traced_builtin_not():
    res = run("map([1, 2], |x| x * 10)", trace=True)
    assert res.trace == ["call <fn>(1)", "return <fn> -> 10",
                         "call <fn>(2)", "return <fn> -> 20"]


def test_no_value_return_and_defaults_in_call_line():
    res = run('fun g(a, b = 5) { print(a) }\ng(1)', trace=True)
    assert res.trace == ["call g(1, 5)", "return g"]
    assert res.output == ["1"]


def test_nested_order():
    res = run("fun inner(x) { x }\nfun outer(y) { inner(y) + 1 }\nouter(1)", trace=True)
    assert res.trace == ["call outer(1)", "call inner(1)", "return inner -> 1", "return outer -> 2"]


def test_error_has_no_return_line_and_keeps_partial_trace():
    res = run("fun bad(n) { 10 / n }\nbad(0)", trace=True)
    assert res.value is None
    assert res.trace == ["call bad(0)"]
    assert [d.code for d in res.diagnostics] == ["DIV_ZERO"]


def test_deterministic_trace():
    src = "fun f(n) { if n == 0 { 0 } else { f(n - 1) } }\nf(3)"
    assert run(src, trace=True).trace == cellar.Interpreter().run(src, trace=True).trace
