"""Boundary tests s01_core_strings -> s02_decimals."""
import pathlib
import sys
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import cellar  # noqa: E402


def run(src, **kw):
    return cellar.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_dec_token_keeps_scale():
    from cellar.lexer import tokenize
    toks = [t for t in tokenize("12.50") if t.kind not in ("NEWLINE", "EOF")]
    assert toks[0].kind == "DEC"
    assert str(toks[0].value) == "12.50"
    assert (toks[0].line, toks[0].col) == (1, 1)


def test_dec_scales():
    assert run("12.50 + 1.5").value == Decimal("14.00")
    assert str(run("2.0 * 3.00").value) == "6.000"
    assert str(run("1.25 - 0.25").value) == "1.00"


def test_dec_printed_form():
    res = run("print(3.10, -0.5, 1_000.0)")
    assert res.output == ["3.10 -0.5 1000.0"]


def test_dec_compare_numeric():
    assert run("2.25 > 1.5").value is True
    assert run("1.0 == 1.00").value is True


def test_mixing_int_dec_is_type_mismatch_at_operator():
    # runtime error after s02; the same code/position is reported statically after s06
    res = run("print(0)\n1 + 1.5")
    assert res.value is None
    assert errs(res.diagnostics) == [("TYPE_MISMATCH", 2, 3)]


def test_dec_division_not_allowed():
    res = run("1.0 / 2.0")
    assert errs(res.diagnostics) == [("TYPE_MISMATCH", 1, 5)]


def test_python_value_type_and_determinism():
    r1 = run("0.1 + 0.2")
    r2 = cellar.Interpreter().run("0.1 + 0.2")
    assert isinstance(r1.value, Decimal)
    assert r1.value == r2.value == Decimal("0.3")


def test_malformed_dec_never_raises():
    for src in ["12.", ".5", "1._5", "1.2.3"]:
        diags = cellar.Interpreter().check(src)
        assert all(d.code in ("SYNTAX",) for d in diags if d.severity == "error")
