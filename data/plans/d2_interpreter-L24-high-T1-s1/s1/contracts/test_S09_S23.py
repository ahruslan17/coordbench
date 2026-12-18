"""Boundary tests S09/S10 (types) -> S23 (host functions)."""
from decimal import Decimal

import tally


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_str_signature_roundtrip():
    interp = tally.Interpreter()
    interp.register_host("greet", lambda s: "hi " + s, "(Str) -> Str")
    assert interp.run('greet("bob")').value == "hi bob"


def test_wrong_argument_type_at_paren():
    interp = tally.Interpreter()
    interp.register_host("greet", lambda s: "hi " + s, "(Str) -> Str")
    res = interp.run("greet(1)")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 6)


def test_generic_list_argument():
    interp = tally.Interpreter()
    interp.register_host("total", lambda xs: sum(xs), "(List[Int]) -> Int")
    assert interp.run("total([1, 2, 3])").value == 6
    res = interp.run('total([1, "a"])')
    assert [d.code for d in errors(res.diagnostics)] == ["TYPE_MISMATCH"]


def test_decimal_signature():
    interp = tally.Interpreter()
    interp.register_host("twice", lambda d: d * 2, "(Dec) -> Dec")
    assert interp.run("twice(1.25)").value == Decimal("2.50")


def test_bool_result_is_not_int():
    interp = tally.Interpreter()
    interp.register_host("bad", lambda v: True, "(Int) -> Int")
    res = interp.run("bad(1)")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["HOST_ERROR"]
    assert (errs[0].line, errs[0].col) == (1, 4)


def test_host_name_is_statically_defined():
    interp = tally.Interpreter()
    interp.register_host("double", lambda v: v * 2, "(Int) -> Int")
    assert errors(interp.check("double(1)")) == []
    assert [d.code for d in errors(tally.Interpreter().check("double(1)"))] == ["UNDEFINED"]
