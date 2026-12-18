"""Boundary tests S16 -> S17 (stack strings, uncatchable limits)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def first_error(res):
    return [d for d in res.diagnostics if d.severity == "error"][0]


def test_function_frame():
    err = first_error(run('fun f() { throw "X" }\nf()'))
    assert err.code == "X"
    assert err.message == "f@1:11 <- main@2:2"


def test_lambda_frame():
    err = first_error(run("let g = |x| 1 / x\ng(0)"))
    assert err.code == "DIV_ZERO"
    assert err.message == "<fn>@1:15 <- main@2:2"


def test_callback_frame_uses_builtin_paren():
    err = first_error(run("map([0], |x| 1 / x)"))
    assert err.message == "<fn>@1:16 <- main@1:4"


def test_nested_frames():
    err = first_error(run("fun a(z) { 10 / z }\nfun b() { a(0) }\nb()"))
    assert err.message == "a@1:15 <- b@2:12 <- main@3:2"


def test_limits_are_not_caught():
    assert first_error(run("fun r(n) { r(n + 1) }\ntry { r(0) } catch e { 0 }")).code == "DEPTH_LIMIT"
    assert first_error(run("try { while true { } } catch e { 0 }")).code == "STEP_LIMIT"


def test_catch_inside_function_restores_stack():
    assert run("fun f(z) { try { 1 / z } catch e { -1 } }\nf(0)\nf(0) + f(1)").value == 0
