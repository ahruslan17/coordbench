"""Boundary tests S01 (core) -> S04 (logical operators)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_precedence_and_binds_tighter_than_or():
    assert run("true or false and false").value is True
    assert run("false and true or true").value is True


def test_not_binds_tighter_than_comparison():
    assert run("not true == false").value is True


def test_logical_is_looser_than_comparison():
    assert run("1 < 2 and 3 > 2").value is True


def test_short_circuit_skips_right_operand_errors():
    res = run("let z = 0\nfalse and 1 / z == 0")
    assert errors(res.diagnostics) == []
    assert res.value is False
    res = run("let z = 0\ntrue or 1 / z == 0")
    assert errors(res.diagnostics) == []
    assert res.value is True


def test_right_operand_evaluated_when_needed():
    res = run("let z = 0\ntrue and 1 / z == 0")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["DIV_ZERO"]
    assert (errs[0].line, errs[0].col) == (2, 12)


def test_non_bool_operand_is_type_mismatch_at_operator():
    res = run("1 and true")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 3)


def test_not_on_int_is_type_mismatch():
    res = run("not 1")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 1)
