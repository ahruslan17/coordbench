"""Boundary tests s08_functions -> s10_lambdas."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import cellar  # noqa: E402


def run(src, **kw):
    return cellar.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_lambda_values():
    assert run("let f = |x| x * 2\nf(3)").value == 6
    assert run("let k = || 7\nk()").value == 7
    assert run("let f = |x| x\nprint(f)").output == ["<fn>"]


def test_higher_order_builtins():
    assert run("map([1, 2, 3], |x| x + 1)").value == [2, 3, 4]
    assert run("filter([1, 2, 3, 4], |x| x % 2 == 0)").value == [2, 4]
    assert run("reduce([1, 2, 3], |a, b| a + b, 0)").value == 6
    assert run("reduce([], |a, b| a + b, 10)").value == 10


def test_named_functions_are_values():
    src = "fun twice(f, x) { f(f(x)) }\nfun inc(n) { n + 1 }\ntwice(inc, 5)"
    assert run(src).value == 7
    assert run("fun inc(n) { n + 1 }\nmap([1], inc)").value == [2]


def test_returning_lambda_closure():
    assert run("fun adder(n) { |x| x + n }\nlet a = adder(10)\na(5)").value == 15


def test_lambda_arity_runtime():
    res = run("let f = |x| x\nf(1, 2)")
    assert errs(res.diagnostics) == [("ARITY", 2, 2)]


def test_builtin_errors_at_paren():
    assert errs(run("map(5, |x| x)").diagnostics) == [("TYPE_MISMATCH", 1, 4)]
    assert errs(run("filter([1], |x| x)").diagnostics) == [("TYPE_MISMATCH", 1, 7)]


def test_ret_inside_lambda_block_allowed():
    assert run("let f = |x| { ret x + 1 }\nf(1)").value == 2
