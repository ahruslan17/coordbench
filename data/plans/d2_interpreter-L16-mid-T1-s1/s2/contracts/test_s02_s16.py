"""Boundary tests s02_decimals -> s16_inputs."""
import pathlib
import sys
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import cellar  # noqa: E402


def run(src, **kw):
    return cellar.Interpreter(kw.pop("files", None)).run(src, **kw)


def test_decimal_input_keeps_scale():
    res = run("print(p)\np + 0.25", inputs={"p": Decimal("1.50")})
    assert res.output == ["1.50"]
    assert res.value == Decimal("1.75")


def test_decimal_input_static_type():
    res = run("p + 1", inputs={"p": Decimal("1.5")})
    assert [d.code for d in res.diagnostics if d.severity == "error"] == ["TYPE_MISMATCH"]
    assert res.output == []


def test_float_and_nan_rejected():
    for bad in (1.5, Decimal("NaN"), Decimal("Infinity")):
        res = run("1", inputs={"x": bad})
        assert [d.code for d in res.diagnostics] == ["INPUT"]
        d = res.diagnostics[0]
        assert (d.file, d.line, d.col) == ("<inputs>", 1, 1)
        assert res.value is None and res.output == []
