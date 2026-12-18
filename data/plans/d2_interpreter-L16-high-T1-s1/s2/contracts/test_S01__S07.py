"""Boundary tests S01 (core) -> S07 (Functions)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def check(src):
    return tally.Interpreter().check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_defaults_see_earlier_params():
    assert run("fn f(a, b = a * 2) { a + b }\nf(3)").value == 9


def test_arity_errors_at_paren():
    assert errs(run("fn f(a) { a }\nf()").diagnostics) == [("ARITY", 2, 2)]
    assert errs(run("fn f(a) { a }\nf(1, 2)").diagnostics) == [("ARITY", 2, 2)]
    assert errs(run("fn f(a) { a }\nf(1, a = 2)").diagnostics) == [("ARITY", 2, 2)]
    assert errs(run("fn f(a) { a }\nf(b = 2)").diagnostics) == [("ARITY", 2, 2)]


def test_ret_and_bare_ret():
    assert run("fn f(x) { if x > 0 { ret 1 }\n2 }\nf(5)").value == 1
    assert run("fn g() { ret }\ng()").value is None


def test_ret_outside_function():
    assert errs(check("ret 1")) == [("SYNTAX", 1, 1)]


def test_printed_form_and_recursion():
    assert run("fn f() { 1 }\nprint(f)").output == ["<fn f>"]
    assert run("fn fact(n) { if n <= 1 { 1 } else { n * fact(n - 1) } }\nfact(10)").value == 3628800


def test_depth_limit_not_recursion_error():
    r = run("fn f(n) { f(n + 1) }\nf(0)")
    assert [d.code for d in r.diagnostics if d.severity == "error"] == ["DEPTH_LIMIT"]
    d = [x for x in r.diagnostics if x.severity == "error"][0]
    assert (d.line, d.col) == (1, 12)


def test_depth_500_is_allowed():
    src = "fn f(n) { if n == 0 { 0 } else { 1 + f(n - 1) } }\nf(499)"
    assert run(src).value == 499


def test_calling_non_function():
    assert errs(run("let x = 1\nx(2)").diagnostics) == [("TYPE_MISMATCH", 2, 2)]
