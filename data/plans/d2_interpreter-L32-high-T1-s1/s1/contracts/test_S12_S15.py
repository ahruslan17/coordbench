"""Boundary tests S12 -> S15 (loop variables and closures)."""
import knob


def test_for_variable_shadowing():
    diags = knob.Interpreter().check("let x = 1\nfor x in [1] { }")
    assert [(d.code, d.line, d.col) for d in diags if d.severity == "error"] == [("SHADOWED", 2, 5)]


def test_closure_per_iteration():
    src = "var fs = []\nfor i in [1, 2] {\nfun g() { i }\nfs = push(fs, g)\n}\nfs[0]() * 10 + fs[1]()"
    assert knob.Interpreter().run(src).value == 12
