"""Boundary tests S14 (closures) -> S15 (lambdas)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_lambda_captures_by_reference():
    res = run("var k = 2\nlet f = |x| x * k\nk = 3\nf(2)")
    assert errors(res.diagnostics) == []
    assert res.value == 6


def test_lambda_arity_error_at_paren():
    res = run("let f = |x| x\nf(1, 2)")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["ARITY"]
    assert (errs[0].line, errs[0].col) == (2, 2)


def test_lambda_printed_form():
    res = run("print(|x| x)")
    assert res.output == ["<fn>"]


def test_function_returning_lambda():
    res = run("fun mul(n) { |x| x * n }\nlet t = mul(3)\nt(4)")
    assert res.value == 12


def test_zero_parameter_lambda():
    assert run("let f = || 7\nf()").value == 7


def test_lambda_cannot_assign_captured_let():
    errs = errors(tally.Interpreter().check("let a = 1\nlet f = |x| { a = x }\nf(1)"))
    assert [d.code for d in errs] == ["IMMUTABLE"]
    assert (errs[0].line, errs[0].col) == (2, 15)
