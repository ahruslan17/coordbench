"""Boundary tests b_S02_S23: arithmetic helpers <-> static constant folding."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_spec_examples():
    assert errs(check("1 / 0")) == [("DIV_ZERO", 1, 3)]
    assert errs(check("9223372036854775807 + 1")) == [("OVERFLOW", 1, 21)]
    assert "DIV_ZERO" not in [c for c, _, _ in errs(check("const z = 0\n10 / z"))]


def test_nested_constant_expression():
    assert errs(check("(1 + 2) / (3 - 3)")) == [("DIV_ZERO", 1, 9)]
    assert errs(check("5 % 0")) == [("DIV_ZERO", 1, 3)]


def test_min_div_minus_one_and_remainder():
    assert errs(check("(-9223372036854775807 - 1) / -1")) == [("OVERFLOW", 1, 28)]
    assert errs(check("(-9223372036854775807 - 1) % -1")) == []


def test_only_innermost_failure_reported():
    assert errs(check("(1 / 0) + 1")) == [("DIV_ZERO", 1, 4)]


def test_unary_minus_overflow():
    assert errs(check("-(-9223372036854775807 - 1)")) == [("OVERFLOW", 1, 1)]


def test_multiplication_overflow():
    assert errs(check("3037000500 * 3037000500")) == [("OVERFLOW", 1, 12)]


def test_unreachable_branch_is_still_checked():
    assert errs(check("if false { 1 / 0 }")) == [("DIV_ZERO", 1, 14)]


def test_dec_constants_are_fine():
    assert errs(check("1.5 * 2")) == []


def test_literal_overflow_not_double_reported():
    assert errs(check("9223372036854775808 + 1")) == [("OVERFLOW", 1, 1)]


def test_static_error_prevents_run():
    res = run("print(1)\n1 / 0")
    assert res.output == []
    assert [d.code for d in res.diagnostics] == ["DIV_ZERO"]
