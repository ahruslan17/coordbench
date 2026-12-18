"""Boundary tests S02 (Decimal numbers) -> S14 (Constant folding checks)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def check(src):
    return tally.Interpreter().check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_dec_division_reported_once_as_type_mismatch():
    assert errs(check("1.5 / 0")) == [("TYPE_MISMATCH", 1, 5)]


def test_dec_constants_fold_without_errors():
    assert errs(check("2.5 * 4 + 0.1")) == []


def test_int_part_of_mixed_expression():
    assert errs(check("2.5 * 4 + 1 / 0")) == [("DIV_ZERO", 1, 13)]
