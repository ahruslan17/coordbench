"""Boundary tests b_S14_S22: functions/lambdas <-> formatter."""
import knob


def fmt(src):
    return knob.Interpreter().format_source(src)


def same_behaviour(src, files=None):
    interp = knob.Interpreter(files=files)
    a = interp.run(src)
    b = interp.run(interp.format_source(src))
    assert (a.value, a.output, [d.code for d in a.diagnostics]) == (
        b.value, b.output, [d.code for d in b.diagnostics])


def test_lambdas_and_calls():
    src = "const f=|x,y|x+y\nprint(map([1,2],|v|v*2))"
    assert fmt(src) == "const f = |x, y| x + y\nprint(map([1, 2], |v| v * 2))\n"
    same_behaviour(src)


def test_zero_param_lambda():
    assert fmt("const g=||1") == "const g = || 1\n"


def test_func_defaults_and_named_args():
    src = "func inc(x,d=1){x+d}\ninc(5,d=2)"
    assert fmt(src) == "func inc(x, d = 1) {\n    x + d\n}\ninc(5, d = 2)\n"
    same_behaviour(src)


def test_lambda_block_body_with_return():
    out = fmt("const g = |x| { return x }")
    assert out == "const g = |x| {\n    return x\n}\n"
    assert fmt(out) == out
