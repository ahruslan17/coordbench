"""Boundary tests S15 -> S30 (inputs in scopes)."""
import knob


def errors(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_shadowing_an_input():
    res = knob.Interpreter().run("if true { let n = 1\nn }", inputs={"n": 1})
    assert errors(res.diagnostics) == [("SHADOWED", 1, 15)]


def test_redeclaring_an_input():
    res = knob.Interpreter().run("let n = 2\nn", inputs={"n": 1})
    assert errors(res.diagnostics) == [("REDECLARED", 1, 5)]


def test_check_has_no_inputs():
    assert errors(knob.Interpreter().check("n + 1")) == [("UNDEFINED", 1, 1)]


def test_functions_see_inputs_and_no_warning():
    res = knob.Interpreter().run("fun f() { n }\nf()", inputs={"n": 7, "unused": 1})
    assert res.value == 7
    assert res.diagnostics == []
