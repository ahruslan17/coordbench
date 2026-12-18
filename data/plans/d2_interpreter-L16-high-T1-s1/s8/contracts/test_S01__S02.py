"""Boundary tests S01 (core) -> S02 (Decimal numbers)."""
import pathlib
import sys
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_scale_kept_on_add_and_mul():
    assert run("12.50 + 1.5").value == Decimal("14.00")
    assert str(run("2.0 * 3.00").value) == "6.000"


def test_int_promoted_to_dec():
    r = run("print(0.10 + 1)")
    assert r.output == ["1.10"]


def test_dec_division_is_type_mismatch_at_operator():
    r = run("let a = 1.0\nlet b = 2.0\nprint(a / b)")
    assert errs(r.diagnostics) == [("TYPE_MISMATCH", 3, 9)]
    assert r.value is None


def test_numeric_equality_across_scales():
    assert run("1.0 == 1.00").value is True
    assert run("1 == 1.0").value is True


def test_negative_zero_not_printed():
    assert run("print(0.0 * -1)").output == ["0.0"]


def test_dec_growth_is_bounded():
    src = "let d = 1.1\n" + "d = d * d\n" * 15 + "print(1)"
    r = run(src)
    assert [d.code for d in r.diagnostics if d.severity == "error"] == ["SIZE_LIMIT"]
    assert r.output == []
