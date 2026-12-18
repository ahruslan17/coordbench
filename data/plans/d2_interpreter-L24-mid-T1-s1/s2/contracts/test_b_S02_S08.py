"""Boundary tests b_S02_S08: Dec values <-> static type inference."""
from decimal import Decimal

import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_dec_annotation_ok():
    assert run("const d: Dec = 1.5\nd").value == Decimal("1.5")


def test_mixed_arithmetic_infers_dec():
    assert errs(check("const x: Dec = 2 * 1.5")) == []
    assert run("const x: Dec = 2 * 1.5\nx").value == Decimal("3.0")


def test_int_not_assignable_to_dec():
    assert errs(check("const d: Dec = 1")) == [("TYPE_MISMATCH", 1, 16)]


def test_dec_not_assignable_to_int():
    assert errs(check("const x: Int = 1.5 + 1")) == [("TYPE_MISMATCH", 1, 16)]


def test_static_dec_division_at_operator():
    assert errs(check("const a = 1.5\nconst b = a / 2.0")) == [("TYPE_MISMATCH", 2, 13)]


def test_comparison_of_mixed_numbers_is_bool():
    assert errs(check("const b: Bool = 1 < 1.5")) == []
