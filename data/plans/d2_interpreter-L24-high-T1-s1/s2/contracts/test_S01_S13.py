"""Boundary tests S01 (core) -> S13 (functions)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_arity_error_at_paren():
    res = run("fun f(a, b) { a + b }\nf(1)")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["ARITY"]
    assert (errs[0].line, errs[0].col) == (2, 2)


def test_parameter_given_twice_is_arity():
    res = run("fun f(a) { a }\nf(1, a = 2)")
    assert [d.code for d in errors(res.diagnostics)] == ["ARITY"]


def test_default_refers_to_earlier_parameter():
    assert run("fun g(a, b = a * 2) { a + b }\ng(3)").value == 9


def test_recursion():
    src = "fun fact(n) { if n <= 1 { 1 } else { n * fact(n - 1) } }\nfact(10)"
    assert run(src).value == 3628800


def test_return_outside_function_is_syntax():
    errs = errors(tally.Interpreter().check("return 1"))
    assert [d.code for d in errs] == ["SYNTAX"]
    assert (errs[0].line, errs[0].col) == (1, 1)


def test_printed_form_of_function():
    res = run("fun f() { 1 }\nprint(f)")
    assert res.output == ["<fn f>"]


def test_arguments_left_to_right():
    src = "fun p(x) { print(x)\nx }\nfun f(a, b) { a + b }\nf(p(1), p(2))"
    res = run(src)
    assert res.output == ["1", "2"]
    assert res.value == 3


def test_overflow_inside_function_at_operator():
    res = run("fun f(x) { x * x }\nf(4294967296)")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["OVERFLOW"]
    assert (errs[0].line, errs[0].col) == (1, 14)


def test_deep_recursion_is_depth_limit_not_crash():
    res = run("fun r(n) { r(n + 1) }\nr(0)")
    assert [d.code for d in errors(res.diagnostics)] == ["DEPTH_LIMIT"]
    assert res.value is None


def test_return_without_value_is_no_value():
    res = run("fun f() { return }\nlet x = f()")
    assert [d.code for d in errors(res.diagnostics)] == ["NO_VALUE"]
