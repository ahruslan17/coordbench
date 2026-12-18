"""Boundary tests s08_functions -> s09_closures."""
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


def test_sees_later_assignment():
    assert run("var x = 1\nfun read() { x }\nx = 2\nread()").value == 2


def test_assignment_inside_changes_captured():
    assert run("var x = 1\nfun bump() { x = x + 1 }\nbump()\nbump()\nx").value == 3


def test_counter_factory_keeps_env():
    src = ("fun make() {\n var n = 0\n fun next() { n = n + 1\n n }\n next\n}\n"
           "let c = make()\nc()\nc()\nc()")
    assert run(src).value == 3


def test_shadowed_block():
    assert check("let x = 1\nif true { let x = 2 }") == [("SHADOWED", 2, 15)]


def test_shadowed_param_and_function_name():
    assert check("let x = 1\nfun g(x) { x }") == [("SHADOWED", 2, 7)]
    assert check("fun f(a) { let a = 1 }") == [("SHADOWED", 1, 16)]
    assert check("fun f() { let f = 1 }") == [("SHADOWED", 1, 15)]


def test_same_scope_still_redeclared():
    assert check("let x = 1\nlet x = 2") == [("REDECLARED", 2, 5)]


def test_builtin_names_are_not_shadowing():
    assert run("let len = 3\nlen").value == 3
