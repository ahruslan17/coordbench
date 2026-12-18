"""Boundary tests R01 (core) -> R02 (decimals)."""
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src):
    return tally.Interpreter().run(src)


def errors(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_scale_add_and_mul():
    assert run("12.50 + 1.5").value == Decimal("14.00")
    assert str(run("2.0 * 3.00").value) == "6.000"


def test_int_promotion():
    v = run("2 * 1.50").value
    assert v == Decimal("3.00") and str(v) == "3.00"


def test_division_on_dec_is_type_mismatch_at_operator():
    assert errors(run("1.5 / 2")) == [("TYPE_MISMATCH", 1, 5)]


def test_numeric_comparison_int_dec():
    assert run("1 == 1.0").value is True
    assert run("2.25 > 1.5").value is True


def test_printing_fixed_point():
    assert run("print(3.10, 0.0000001)").output == ["3.10 0.0000001"]


def test_int_overflow_still_checked():
    assert errors(run("const m = 9223372036854775807\nm + 1")) == [("OVERFLOW", 2, 3)]
