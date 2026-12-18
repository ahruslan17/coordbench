"""Boundary tests S02 (Decimal numbers) -> S15 (Inputs)."""
import pathlib
import sys
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def test_decimal_input_keeps_scale():
    r = run("print(price * 2)\nprice", inputs={"price": Decimal("9.90")})
    assert r.output == ["19.80"] and r.value == Decimal("9.90")


def test_non_finite_and_float_rejected():
    for bad in (Decimal("NaN"), Decimal("Infinity"), 1.5):
        r = run("1", inputs={"x": bad})
        assert [d.code for d in r.diagnostics] == ["INPUT"]
        assert (r.diagnostics[0].file, r.diagnostics[0].line, r.diagnostics[0].col) == ("<inputs>", 1, 1)
        assert r.value is None and r.output == []


def test_bool_and_int_inputs():
    assert run("if flag { n } else { 0 }", inputs={"flag": True, "n": 3}).value == 3
    assert [d.code for d in run("1", inputs={"big": 2 ** 63}).diagnostics] == ["INPUT"]
