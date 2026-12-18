"""Boundary tests S08 (let/var) -> S14 (closures)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_closure_assigns_captured_var():
    res = run("var x = 1\nfun bump() { x = x + 1 }\nbump()\nbump()\nx")
    assert errors(res.diagnostics) == []
    assert res.value == 3


def test_closure_cannot_assign_captured_let():
    errs = errors(tally.Interpreter().check("let x = 1\nfun f() { x = 2 }\nf()"))
    assert [d.code for d in errs] == ["IMMUTABLE"]
    assert (errs[0].line, errs[0].col) == (2, 11)


def test_closure_sees_later_assignment():
    res = run("var x = 1\nfun read() { x }\nx = 2\nread()")
    assert res.value == 2


def test_body_let_shadows_parameter():
    res = run("fun f(x) { let x = 2\nx }\nf(1)")
    assert errors(res.diagnostics) == []
    assert res.value == 2


def test_name_declared_after_function_is_undefined():
    errs = errors(tally.Interpreter().check("fun f() { y }\nlet y = 1\nf()"))
    assert [d.code for d in errs] == ["UNDEFINED"]
    assert (errs[0].line, errs[0].col) == (1, 11)
