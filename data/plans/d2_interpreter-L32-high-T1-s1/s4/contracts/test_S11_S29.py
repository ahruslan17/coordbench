"""Boundary tests S11 -> S29 (host signatures and conversions)."""
from decimal import Decimal

import knob


def errors(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def make():
    interp = knob.Interpreter()
    interp.register_host("total", lambda xs: sum(xs), "(List[Int]) -> Int")
    interp.register_host("bad", lambda: "x", "() -> Int")
    interp.register_host("b", lambda: True, "() -> Int")
    interp.register_host("mk", lambda: {"a": [1, 2]}, "() -> Rec")
    interp.register_host("d", lambda x: x + Decimal("0.5"), "(Dec) -> Dec")
    return interp


def test_generic_argument():
    assert make().run("total([1, 2, 3])").value == 6
    assert errors(make().run('total(["a"])')) == [("TYPE_MISMATCH", 1, 6)]


def test_wrong_result_type_is_host_error():
    assert errors(make().run("bad()")) == [("HOST_ERROR", 1, 4)]
    assert errors(make().run("b()")) == [("HOST_ERROR", 1, 2)]


def test_conversions():
    assert make().run("mk().a").value == [1, 2]
    assert make().run("d(1.0)").value == Decimal("1.5")
