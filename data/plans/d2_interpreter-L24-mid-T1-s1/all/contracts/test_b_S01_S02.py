"""Boundary tests b_S01_S02: core evaluator <-> Decimal numbers."""
from decimal import Decimal

import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_dec_add_keeps_max_scale():
    res = run("1.5 + 2")
    assert res.value == Decimal("3.5")
    assert str(res.value) == "3.5"


def test_dec_mul_sums_scales():
    res = run("2.0 * 3.00")
    assert str(res.value) == "6.000"


def test_dec_printed_form_and_mixed_sub():
    res = run("print(3.10, 1 - 0.25)")
    assert res.output == ["3.10 0.75"]


def test_negative_zero_is_normalised():
    assert run("print(-0.0)").output == ["0.0"]


def test_int_dec_equality_promotes():
    assert run("1 == 1.0").value is True
    assert run("2.25 > 1.5").value is True


def test_dec_division_is_type_mismatch_at_operator():
    res = run("const a = 1.5\na / 2.0")
    assert errs(res.diagnostics) == [("TYPE_MISMATCH", 2, 3)]
    assert res.value is None


def test_dec_remainder_is_type_mismatch():
    res = run("const a = 1.5\na % 2")
    assert errs(res.diagnostics) == [("TYPE_MISMATCH", 2, 3)]


def test_int_overflow_still_applies():
    res = run("const m = 9223372036854775807\nm + 1")
    assert errs(res.diagnostics) == [("OVERFLOW", 2, 3)]


def test_dec_is_exact_beyond_28_digits():
    res = run("123456789012345678901234567890.5 * 2")
    assert res.value == Decimal("246913578024691357802469135781.0")


def test_python_value_type():
    assert isinstance(run("0.5").value, Decimal)
