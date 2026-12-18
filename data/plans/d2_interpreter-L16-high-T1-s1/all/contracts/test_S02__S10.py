"""Boundary tests S02 (Decimal numbers) -> S10 (Sorting)."""
import pathlib
import sys
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_mixed_numbers():
    assert run("sort([2, 1.5, 1])").value == [1, Decimal("1.5"), 2]


def test_stable_equal_numbers_keep_scale():
    r = run("print(sort([1.00, 1, 0.5, 1.0]))")
    assert r.output == ["[0.5, 1.00, 1, 1.0]"]


def test_bool_is_not_number():
    assert errs(run("sort([1, true])").diagnostics) == [("TYPE_MISMATCH", 1, 1)]
