"""Boundary tests S01 -> S07 (records)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def errors(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_missing_field_at_name():
    assert errors(run("{| a: 1 |}.b").diagnostics) == [("FIELD", 1, 12)]


def test_duplicate_field_is_static_redeclared():
    assert errors(knob.Interpreter().check("{| a: 1, a: 2 |}")) == [("REDECLARED", 1, 10)]


def test_printed_form():
    assert run('print({| a: 1, b: "x" |}, {| |})').output == ['{a: 1, b: "x"} {}']


def test_equality_ignores_order():
    assert run("{| a: 1, b: 2 |} == {| b: 2, a: 1 |}").value is True


def test_with_keeps_field_position():
    value = run('with({| a: 1, b: 2 |}, "a", 9)').value
    assert value == {"a": 9, "b": 2}
    assert list(value) == ["a", "b"]
    value = run('with({| a: 1 |}, "z", 0)').value
    assert list(value) == ["a", "z"]


def test_dot_on_non_record():
    assert errors(run("let n = 1\nn.a").diagnostics) == [("TYPE_MISMATCH", 2, 2)]
