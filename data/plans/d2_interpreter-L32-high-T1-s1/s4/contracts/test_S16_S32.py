"""Boundary tests S16 -> S32 (functions and lambdas in the formatter)."""
import knob


def fmt(src):
    out = knob.Interpreter().format_source(src)
    assert knob.Interpreter().format_source(out) == out
    return out


def test_lambda_inline():
    assert fmt("map(xs,|x|x+1)") == "map(xs, |x| x + 1)\n"


def test_lambda_block_body():
    assert fmt("let f=|a,b|{a+b}") == "let f = |a, b| {\n    a + b\n}\n"


def test_fun_defaults_and_named_args():
    src = "fun inc(x,d=1){x+d}\ninc(5,d=2)"
    out = fmt(src)
    assert out == "fun inc(x, d = 1) {\n    x + d\n}\ninc(5, d = 2)\n"
    assert knob.Interpreter().run(out).value == 7
