"""Boundary tests S09 -> S12 (loop control and loop variables)."""
import knob


def check(src):
    return [(d.code, d.line, d.col) for d in knob.Interpreter().check(src) if d.severity == "error"]


def test_break_continue_outside_loop():
    assert check("break") == [("SYNTAX", 1, 1)]
    assert check("continue") == [("SYNTAX", 1, 1)]
    assert check("if true { break }") == [("SYNTAX", 1, 11)]


def test_break_ends_loop():
    assert knob.Interpreter().run("while true { break }\n1").value == 1


def test_for_variable_is_immutable():
    assert check("for x in [1] { x = 2 }") == [("IMMUTABLE", 1, 16)]


def test_fresh_let_per_iteration():
    res = knob.Interpreter().run("var n = 0\nfor x in [1, 2] { let y = x\nn = n + y }\nn")
    assert res.value == 3
