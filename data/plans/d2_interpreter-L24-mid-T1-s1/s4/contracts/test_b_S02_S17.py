"""Boundary tests b_S02_S17: Dec arithmetic <-> math builtins."""
from decimal import Decimal

import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_round_half_even_and_scale():
    assert str(run("round(2.345, 2)").value) == "2.34"
    assert run("round(2.5, 0)").value == Decimal("2")
    assert run("round(3.5, 0)").value == Decimal("4")
    assert str(run("round(1.005, 2)").value) == "1.00"
    assert str(run("round(1.2, 3)").value) == "1.200"


def test_min_max_abs():
    assert run("min(3, 5)").value == 3
    assert run("max(3, 5)").value == 5
    assert run("min(2.5, 1.25)").value == Decimal("1.25")
    assert str(run("abs(-2.50)").value) == "2.50"
    assert run("abs(-5)").value == 5


def test_mixed_types_rejected():
    assert errs(run("min(1, 2.0)").diagnostics) == [("TYPE_MISMATCH", 1, 1)]


def test_pow():
    assert run("pow(2, 10)").value == 1024
    assert run("pow(2, 62)").value == 4611686018427387904
    assert run("pow(0, 0)").value == 1
    assert run("pow(-1, 1000000000001)").value == -1


def test_pow_errors():
    assert errs(run("pow(2, 63)").diagnostics) == [("OVERFLOW", 1, 1)]
    assert errs(run("pow(2, -1)").diagnostics) == [("ARG", 1, 1)]
    assert errs(run("pow(2, 1000000000000)").diagnostics) == [("OVERFLOW", 1, 1)]


def test_abs_min_overflows():
    assert errs(run("abs(-9223372036854775807 - 1)").diagnostics) == [("OVERFLOW", 1, 1)]


def test_round_negative_places():
    assert errs(run("round(1.5, -1)").diagnostics) == [("ARG", 1, 1)]
