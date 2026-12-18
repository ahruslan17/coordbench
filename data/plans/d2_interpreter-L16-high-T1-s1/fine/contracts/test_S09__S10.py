"""Boundary tests S09 (Dates) -> S10 (Sorting)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_sort_dates():
    v = run("sort([@2024-03-01, @2023-12-31, @2024-01-15])").value
    assert v == [datetime.date(2023, 12, 31), datetime.date(2024, 1, 15), datetime.date(2024, 3, 1)]


def test_dates_mixed_with_numbers():
    assert errs(run("sort([@2024-01-01, 1])").diagnostics) == [("TYPE_MISMATCH", 1, 1)]
