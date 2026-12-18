"""Boundary tests S01 -> S09 (let vs var)."""
import knob


def check(src):
    return [(d.code, d.line, d.col) for d in knob.Interpreter().check(src) if d.severity == "error"]


def test_var_is_mutable():
    assert knob.Interpreter().run("var x = 1\nx = x + 1\nx").value == 2


def test_let_is_immutable_at_target():
    assert check("let x = 1\nx = 2") == [("IMMUTABLE", 2, 1)]


def test_assign_undeclared():
    assert check("y = 1") == [("UNDEFINED", 1, 1)]


def test_redeclared_var():
    assert check("var x = 1\nvar x = 2") == [("REDECLARED", 2, 5)]


def test_inner_block_assigns_outer_var():
    assert knob.Interpreter().run("var t = 0\nif true { t = 5 }\nt").value == 5


def test_static_error_prevents_execution():
    res = knob.Interpreter().run("print(1)\nlet x = 1\nx = 2")
    assert res.output == []
    assert res.value is None
    assert [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"] == [("IMMUTABLE", 3, 1)]
