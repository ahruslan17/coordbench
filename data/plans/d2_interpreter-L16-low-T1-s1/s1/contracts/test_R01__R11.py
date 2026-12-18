"""Boundary tests R01 (core) -> R11 (dates)."""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src):
    return tally.Interpreter().run(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_literal_and_builtins():
    assert run("@2024-03-01").value == date(2024, 3, 1)
    assert run("add_days(@2024-02-28, 2)").value == date(2024, 3, 1)
    assert run("weekday(@2024-03-01)").value == 5
    assert run("diff_days(@2024-03-01, @2024-02-28)").value == 2


def test_invalid_date_static_syntax():
    assert errs(tally.Interpreter().check("const d = @2023-02-29")) == [("SYNTAX", 1, 11)]


def test_comparison_and_printing():
    assert run("@2024-01-01 < @2024-01-02").value is True
    assert run("print(@2024-03-01, [@2024-03-01])").output == ["2024-03-01 [2024-03-01]"]


def test_type_errors():
    assert errs(run('add_days(@2024-01-01, "x")').diagnostics) == [("TYPE_MISMATCH", 1, 1)]
    assert errs(run("@2024-01-01 + 1").diagnostics) == [("TYPE_MISMATCH", 1, 13)]
