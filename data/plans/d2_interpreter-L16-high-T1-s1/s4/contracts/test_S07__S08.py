"""Boundary tests S07 (Functions) -> S08 (Closures)."""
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


def test_sees_later_assignment():
    assert run("let x = 1\nfn read() { x }\nx = 2\nread()").value == 2


def test_assignment_inside_changes_outer():
    assert run("let x = 1\nfn bump() { x = x + 1 }\nbump()\nbump()\nx").value == 3


def test_counter_factory():
    src = "fn mk() { let c = 0\nfn inc() { c = c + 1\nc }\ninc }\nlet f = mk()\nf()\nf()"
    assert run(src).value == 2


def test_independent_counters():
    src = "fn mk() { let c = 0\nfn inc() { c = c + 1\nc }\ninc }\nlet a = mk()\nlet b = mk()\na()\na()\nb()"
    assert run(src).value == 1


def test_shadowing_params_allowed():
    assert run("let x = 1\nfn f(x) { x }\nf(5)").value == 5
    assert errs(check("fn f(a) { let a = 2\na }\nf(1)")) == []


def test_name_declared_after_function_is_undefined():
    assert errs(check("fn f() { y }\nlet y = 1\nf()")) == [("UNDEFINED", 1, 10)]
