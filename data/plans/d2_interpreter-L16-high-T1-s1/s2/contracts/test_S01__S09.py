"""Boundary tests S01 (core) -> S09 (Dates)."""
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


def test_literal_and_print():
    assert run("@2024-03-01").value == datetime.date(2024, 3, 1)
    assert run("print(@2024-03-01, [@2024-01-02])").output == ["2024-03-01 [2024-01-02]"]


def test_invalid_date_literal():
    assert errs(check("@2024-02-30")) == [("SYNTAX", 1, 1)]
    assert errs(check("let d = @2024-1-01")) == [("SYNTAX", 1, 9)]


def test_builtins():
    assert run("add_days(@2024-02-28, 2)").value == datetime.date(2024, 3, 1)
    assert run("diff_days(@2024-03-01, @2024-02-28)").value == 2
    assert run("weekday(@2024-03-03)").value == 7


def test_overflow_and_types():
    assert errs(run("add_days(@9999-12-31, 1)").diagnostics) == [("OVERFLOW", 1, 9)]
    assert errs(run('weekday("x")').diagnostics) == [("TYPE_MISMATCH", 1, 9)]
    assert errs(run("weekday()").diagnostics) == [("ARITY", 1, 8)]


def test_comparisons():
    assert run("@2024-01-01 < @2024-01-02").value is True
    assert run("@2024-01-01 == @2024-01-01").value is True
