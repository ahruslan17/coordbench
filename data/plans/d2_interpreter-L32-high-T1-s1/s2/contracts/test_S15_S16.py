"""Boundary tests S15 -> S16 (lambdas as closures)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def test_lambda_captures_by_reference():
    assert run("var k = 10\nlet f = |x| x + k\nk = 20\nf(1)").value == 21


def test_lambda_param_shadowing():
    diags = knob.Interpreter().check("let x = 1\nlet f = |x| x")
    assert [(d.code, d.line, d.col) for d in diags if d.severity == "error"] == [("SHADOWED", 2, 10)]


def test_printed_form():
    assert run("print(|x| x)").output == ["<fn>"]


def test_curried_and_passed():
    assert run("let add = |a| |b| a + b\nadd(2)(3)").value == 5
    assert run("fun apply(f, v) { f(v) }\napply(|x| x * 3, 4)").value == 12
