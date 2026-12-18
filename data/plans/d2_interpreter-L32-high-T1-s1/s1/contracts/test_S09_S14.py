"""Boundary tests S09 -> S14 (functions)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def check(src):
    return [(d.code, d.line, d.col) for d in knob.Interpreter().check(src) if d.severity == "error"]


def errors(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_function_and_params_are_immutable():
    assert check("fun f() { 1 }\nf = 2") == [("IMMUTABLE", 2, 1)]
    assert check("fun f(a) { a = 1 }") == [("IMMUTABLE", 1, 12)]


def test_default_uses_earlier_param():
    assert run("fun f(a, b = a * 2) { a + b }\nf(3)").value == 9


def test_arity_errors_at_paren():
    assert errors(run("fun f(a) { a }\nf(1, 2)")) == [("ARITY", 2, 2)]
    assert errors(run("fun f(a) { a }\nf(b = 1)")) == [("ARITY", 2, 2)]
    assert errors(run("fun f(a) { a }\nf(1, a = 2)")) == [("ARITY", 2, 2)]


def test_return_outside_function():
    assert check("return 1") == [("SYNTAX", 1, 1)]


def test_printed_form_and_recursion():
    assert run("fun f() { 1 }\nprint(f)").output == ["<fn f>"]
    assert run("fun fact(n) { if n <= 1 { 1 } else { n * fact(n - 1) } }\nfact(10)").value == 3628800


def test_early_return():
    assert run("fun g(x) { if x > 0 { return 1 }\n0 }\ng(5) * 10 + g(-1)").value == 10


def test_no_value_call():
    res = run("fun p() { print(1) }\nlet v = p()\nv")
    assert res.output == ["1"]
    assert errors(res) == [("NO_VALUE", 2, 9)]


def test_arguments_left_to_right():
    res = run("fun two(a, b) { b }\ntwo(print(1), print(2))")
    assert res.output == ["1"]
    assert errors(res) == [("NO_VALUE", 2, 5)]


def test_stack_string_message():
    res = run("fun f(z) { 10 / z }\nf(0)")
    err = [d for d in res.diagnostics if d.severity == "error"][0]
    assert (err.code, err.line, err.col) == ("DIV_ZERO", 1, 15)
    assert err.message == "f@1:15 <- main@2:2"


def test_depth_limit():
    res = run("fun r(n) { r(n + 1) }\nr(0)")
    err = [d for d in res.diagnostics if d.severity == "error"][0]
    assert (err.code, err.line, err.col) == ("DEPTH_LIMIT", 1, 13)
    assert err.message.endswith("main@2:2")
