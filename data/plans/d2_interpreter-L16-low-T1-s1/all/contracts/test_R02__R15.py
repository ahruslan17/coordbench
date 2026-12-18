"""Boundary tests R02 (decimals) -> R15 (host functions)."""
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def errs(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_dec_argument_and_result():
    i = tally.Interpreter()
    i.register_host("half", lambda d: d / 2, "(Dec) -> Dec")
    assert i.run("half(3.00)").value == Decimal("1.5")
    i.register_host("isbig", lambda d: d > 100, "(Dec) -> Bool")
    assert i.run("isbig(150.0)").value is True


def test_int_is_not_dec_at_boundary():
    i = tally.Interpreter()
    i.register_host("isbig", lambda d: d > 100, "(Dec) -> Bool")
    assert errs(i.run("isbig(1)")) == [("TYPE_MISMATCH", 1, 6)]


def test_float_result_is_host_error():
    i = tally.Interpreter()
    i.register_host("f", lambda: 1.5, "() -> Dec")
    assert errs(i.run("f()")) == [("HOST_ERROR", 1, 2)]
