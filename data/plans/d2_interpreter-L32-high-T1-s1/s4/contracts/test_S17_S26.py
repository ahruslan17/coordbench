"""Boundary tests S17 -> S26 (warnings around functions and try)."""
import knob


def warnings(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "warning"]


def test_unreachable_after_return():
    res = knob.Interpreter().run("fun f() {\nreturn 1\nprint(2)\n}\nf()")
    assert warnings(res.diagnostics) == [("UNREACHABLE", 3, 1)]
    assert res.value == 1


def test_exemptions():
    assert warnings(knob.Interpreter().check("try { 1 } catch e { 2 }")) == []
    assert warnings(knob.Interpreter().check("fun f(a) { 1 }\nf(1)")) == []


def test_assigned_only_is_unused():
    assert warnings(knob.Interpreter().check("let _x = 1\nvar y = 0\ny = 1")) == [("UNUSED_VAR", 2, 5)]


def test_warnings_precede_runtime_error():
    res = knob.Interpreter().run("let unused = 1\nlet z = 0\n1 / z")
    assert [(d.code, d.severity) for d in res.diagnostics] == [("UNUSED_VAR", "warning"), ("DIV_ZERO", "error")]
