"""Boundary tests b_S12_S14: call machinery <-> lambdas."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_lambda_call():
    assert run("const f = |x| x * 2\nf(3)").value == 6


def test_zero_param_lambda_called_immediately():
    assert run("(|| 7)()").value == 7


def test_named_arguments_for_lambda():
    assert run("const f = |a, b| a - b\nf(b = 1, a = 5)").value == 4


def test_return_inside_lambda_block():
    assert run("const f = |x| { return x + 1 }\nf(1)").value == 2


def test_printed_form():
    assert run("print(|x| x)").output == ["<fn>"]


def test_returned_lambda_captures_parameter():
    assert run("func adder(n) { |x| x + n }\nadder(2)(5)").value == 7


def test_lambda_arity():
    assert errs(run("const f = |x| x\nf()").diagnostics) == [("ARITY", 2, 2)]


def test_body_has_lowest_precedence():
    assert run("const f = |a| a or false\nf(true)").value is True


def test_lambda_parameter_shadowing():
    assert errs(check("const x = 1\nconst f = |x| x")) == [("SHADOWED", 2, 12)]
