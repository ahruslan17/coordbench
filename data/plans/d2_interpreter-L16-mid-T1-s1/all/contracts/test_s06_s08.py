"""Boundary tests s06_static_types -> s08_functions."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import cellar  # noqa: E402


def run(src, **kw):
    return cellar.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def check(src):
    return errs(cellar.Interpreter().check(src))


def test_calls_defaults_named():
    assert run("fun add(a, b) { a + b }\nadd(2, 3)").value == 5
    assert run("fun inc(x, d = 1) { x + d }\ninc(4)").value == 5
    assert run("fun inc(x, d = 1) { x + d }\ninc(5, d = 2)").value == 7
    assert run("fun f(a, b = a * 2) { a + b }\nf(3)").value == 9


def test_ret_and_recursion():
    src = "fun fact(n) { if n <= 1 { ret 1 }\n n * fact(n - 1) }\nfact(5)"
    assert run(src).value == 120
    assert run("fun f() { ret }\nf()").value is None


def test_printed_form_and_fn_annotation():
    assert run("fun f() { 1 }\nprint(f)").output == ["<fn f>"]
    assert run("fun f() { 1 }\nlet g: Fn = f\ng()").value == 1
    assert check("let g: Fn = 1") == [("TYPE_MISMATCH", 1, 13)]


def test_call_result_unknown_statically_checked_at_runtime():
    res = run('fun f() { "s" }\nlet x: Int = f()')
    assert errs(res.diagnostics) == [("TYPE_MISMATCH", 2, 14)]


def test_arity_errors_at_paren():
    assert errs(run("fun f(a) { a }\nf(1, 2)").diagnostics) == [("ARITY", 2, 2)]
    assert errs(run("fun f(a) { a }\nf(b = 1)").diagnostics) == [("ARITY", 2, 2)]
    assert errs(run("fun f(a) { a }\nf(1, a = 2)").diagnostics) == [("ARITY", 2, 2)]
    assert errs(run("fun f(a) { a }\nf()").diagnostics) == [("ARITY", 2, 2)]


def test_ret_outside_function_is_syntax():
    assert check("ret 1") == [("SYNTAX", 1, 1)]


def test_depth_limit_no_recursion_error():
    res = run("fun f(n) { f(n + 1) }\nf(0)")
    assert [d.code for d in res.diagnostics if d.severity == "error"] == ["DEPTH_LIMIT"]


def test_step_limit():
    src = "fun fib(n) { if n < 2 { n } else { fib(n - 1) + fib(n - 2) } }\nfib(30)"
    res = run(src)
    assert [d.code for d in res.diagnostics if d.severity == "error"] == ["STEP_LIMIT"]
