"""Boundary tests b_S01_S04: parser precedence chain <-> logical operators."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_and_binds_tighter_than_or():
    assert run("true or false and false").value is True
    assert run("false and true or true").value is True


def test_logical_below_comparison():
    assert run("1 < 2 and 3 < 4").value is True


def test_short_circuit_and_skips_right_operand():
    res = run("const z = 0\nfalse and 1 / z == 1")
    assert res.value is False
    assert errs(res.diagnostics) == []


def test_short_circuit_or_skips_right_operand():
    res = run("const z = 0\ntrue or 1 / z == 1")
    assert res.value is True


def test_non_bool_left_operand_at_operator():
    res = run("const z = 1\nz and true")
    assert errs(res.diagnostics) == [("TYPE_MISMATCH", 2, 3)]


def test_non_bool_right_operand_at_operator():
    assert errs(run("true and 1").diagnostics) == [("TYPE_MISMATCH", 1, 6)]


def test_not_on_int_at_not():
    assert errs(run("not 1").diagnostics) == [("TYPE_MISMATCH", 1, 1)]


def test_logical_in_if_condition():
    assert run("if 1 < 2 or false { 1 } else { 2 }").value == 1
