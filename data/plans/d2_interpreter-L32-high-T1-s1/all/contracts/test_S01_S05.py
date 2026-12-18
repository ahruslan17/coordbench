"""Boundary tests S01 -> S05 (logical operators)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def errors(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_operands_must_be_bool():
    assert errors(run("true and 1")) == [("TYPE_MISMATCH", 1, 6)]


def test_and_short_circuit_skips_errors():
    res = run("let z = 0\nfalse and 1 / z == 0")
    assert errors(res) == []
    assert res.value is False


def test_short_circuit_skips_side_effects():
    res = run("false and print(1) == 1")
    assert res.output == []
    assert res.value is False
    res = run("true or print(1) == 1")
    assert res.output == []
    assert res.value is True


def test_precedence():
    assert run("1 < 2 and 2 < 3 or false").value is True
    assert run("false or true and false").value is False


def test_not_binds_tighter_than_comparison():
    assert errors(run("not 1 == 2")) == [("TYPE_MISMATCH", 1, 1)]
    assert run("not false == true").value is True
