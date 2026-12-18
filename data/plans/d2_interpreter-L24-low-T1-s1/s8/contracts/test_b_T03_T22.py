"""Boundary tests b_T03_T22: Decimal inputs."""
import pathlib
import sys
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def test_decimal_input_keeps_scale():
    res = cellar.Interpreter().run("print(price)\nprice + 0.5", inputs={"price": Decimal("1.50")})
    assert res.output == ["1.50"]
    assert res.value == Decimal("2.00")
    assert str(res.value) == "2.00"


def test_nan_decimal_rejected():
    res = cellar.Interpreter().run("1", inputs={"d": Decimal("NaN")})
    assert [d.code for d in res.diagnostics] == ["INPUT"]
    assert res.diagnostics[0].file == "<inputs>"


def test_float_rejected():
    res = cellar.Interpreter().run('print("x")\n1', inputs={"f": 1.5})
    assert [d.code for d in res.diagnostics] == ["INPUT"]
    assert (res.diagnostics[0].line, res.diagnostics[0].col) == (1, 1)
    assert res.output == []
    assert res.value is None
