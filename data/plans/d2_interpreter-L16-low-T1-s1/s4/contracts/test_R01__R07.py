"""Boundary tests R01 (core) -> R07 (functions)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src):
    return tally.Interpreter().run(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_calls_defaults_named():
    assert run("fun add(a, b) { a + b }\nadd(2, 3)").value == 5
    assert run("fun inc(x, d = 1) { x + d }\ninc(5, d = 2)").value == 7
    assert run("fun f(a, b = a * 2) { a + b }\nf(3)").value == 9


def test_arity_at_paren():
    assert errs(run("fun f(a) { a }\nf()").diagnostics) == [("ARITY", 2, 2)]
    assert errs(run("fun f(a) { a }\nf(1, a = 2)").diagnostics) == [("ARITY", 2, 2)]
    assert errs(run("fun f(a) { a }\nf(b = 1)").diagnostics) == [("ARITY", 2, 2)]


def test_ret_and_recursion():
    assert run("fun f() { ret 5\n 6 }\nf()").value == 5
    src = "fun fact(n) { if n < 2 { 1 } else { n * fact(n - 1) } }\nfact(10)"
    assert run(src).value == 3628800


def test_ret_outside_function_is_static():
    res = run('print("x")\nret 1')
    assert errs(res.diagnostics) == [("SYNTAX", 2, 1)]
    assert res.output == []


def test_infinite_recursion_is_depth_limit():
    res = run("fun f() { f() }\nf()")
    assert [d.code for d in res.diagnostics] == ["DEPTH_LIMIT"]


def test_print_function():
    assert run("fun f() { 1 }\nprint(f)").output == ["<fn f>"]
