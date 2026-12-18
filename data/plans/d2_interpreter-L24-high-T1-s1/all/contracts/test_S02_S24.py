"""Boundary tests S02 (decimal) -> S24 (inputs)."""
from decimal import Decimal

import tally


def test_decimal_input_keeps_scale():
    res = tally.Interpreter().run("price * 2.0", inputs={"price": Decimal("9.99")})
    assert res.value == Decimal("19.980")
    assert str(res.value) == "19.980"


def test_decimal_input_static_type():
    res = tally.Interpreter().run("let p: Dec = price\np", inputs={"price": Decimal("1.50")})
    assert [d for d in res.diagnostics if d.severity == "error"] == []
    assert res.value == Decimal("1.50")


def test_float_input_rejected():
    res = tally.Interpreter().run("1", inputs={"x": 1.5})
    assert [d.code for d in res.diagnostics] == ["INPUT"]
    d = res.diagnostics[0]
    assert (d.file, d.line, d.col) == ("<inputs>", 1, 1)
    assert res.value is None
    assert res.output == []
