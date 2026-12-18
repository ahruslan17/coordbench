"""Boundary tests R02 (decimals) -> R10 (math)."""
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src):
    return tally.Interpreter().run(src)


def errs(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_basic():
    assert run("min(3, 5)").value == 3
    assert run("pow(2, 10)").value == 1024
    assert run("max(1.5, 1.25)").value == Decimal("1.5")
    assert run("abs(-3)").value == 3


def test_round_half_even_exact_scale():
    assert str(run("round(2.345, 2)").value) == "2.34"
    assert str(run("round(2.5, 0)").value) == "2"
    assert str(run("round(1.2, 3)").value) == "1.200"


def test_errors_at_function_name():
    assert errs(run("pow(2, -1)")) == [("ARG", 1, 1)]
    assert errs(run("pow(2, 63)")) == [("OVERFLOW", 1, 1)]
    assert errs(run("min(1, 2.0)")) == [("TYPE_MISMATCH", 1, 1)]
    assert errs(run("const x = 1\n x + abs(-9223372036854775807 - 1)")) == [("OVERFLOW", 2, 6)]


def test_arity_at_paren():
    assert errs(run("min(1)")) == [("ARITY", 1, 4)]


def test_huge_pow_is_fast_overflow():
    assert errs(run("pow(2, 1000000000000000000)")) == [("OVERFLOW", 1, 1)]
