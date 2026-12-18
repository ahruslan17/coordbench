"""Boundary tests s02_decimals -> s06_static_types."""
import pathlib
import sys
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import cellar  # noqa: E402


def run(src, **kw):
    return cellar.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def check(src):
    return errs(cellar.Interpreter().check(src))


def test_dec_annotation_ok():
    assert run("let d: Dec = 1.50 * 2.0\nd").value == Decimal("3.000")


def test_dec_annotation_mismatch_at_initializer():
    assert check("let d: Dec = 1") == [("TYPE_MISMATCH", 1, 14)]
    assert check("let i: Int = 1.5") == [("TYPE_MISMATCH", 1, 14)]


def test_static_mixing_at_operator():
    assert check("let a = 1 + 1.5") == [("TYPE_MISMATCH", 1, 11)]
    assert check("let a = 1.0 / 2.0") == [("TYPE_MISMATCH", 1, 13)]


def test_static_error_blocks_execution():
    res = run('print("x")\n2.0 < 1')
    assert res.output == [] and res.value is None
    assert errs(res.diagnostics) == [("TYPE_MISMATCH", 2, 5)]


def test_dec_comparison_typed_bool():
    assert run("let b: Bool = 2.25 > 1.5\nb").value is True
