"""Boundary tests S02 (Decimal numbers) -> S04 (Static types)."""
import pathlib
import sys
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def check(src):
    return tally.Interpreter().check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_dec_annotation_ok():
    assert run("let d: Dec = 1.25\nd").value == Decimal("1.25")


def test_int_does_not_conform_to_dec():
    assert errs(check("let d: Dec = 1")) == [("TYPE_MISMATCH", 1, 14)]


def test_mixed_arith_is_dec():
    assert errs(check("let d: Dec = 1 + 0.5")) == []
    assert errs(check("let i: Int = 1 + 0.5")) == [("TYPE_MISMATCH", 1, 14)]


def test_dec_division_static():
    assert errs(check("1.5 / 2")) == [("TYPE_MISMATCH", 1, 5)]


def test_mixed_comparison_allowed():
    assert run("let b: Bool = 2 > 1.5\nb").value is True
