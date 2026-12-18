"""Boundary tests S04 (Static types) -> S09 (Dates)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def check(src):
    return tally.Interpreter().check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_date_annotation():
    assert run("let d: Date = @2024-01-05\nd").value == datetime.date(2024, 1, 5)


def test_date_arith_static():
    assert errs(check("@2024-01-01 + 1")) == [("TYPE_MISMATCH", 1, 13)]


def test_date_annotation_mismatch():
    assert errs(check("let d: Date = 5")) == [("TYPE_MISMATCH", 1, 15)]


def test_builtin_result_types():
    assert errs(check("let n: Int = add_days(@2024-01-01, 1)")) == [("TYPE_MISMATCH", 1, 14)]
    assert errs(check("let n: Int = weekday(@2024-01-01)")) == []
