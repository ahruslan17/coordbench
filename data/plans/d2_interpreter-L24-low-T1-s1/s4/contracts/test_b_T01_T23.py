"""Boundary tests b_T01_T23: assertions in the run protocol."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_failed_assert_continues():
    res = cellar.Interpreter().run('assert 1 > 2, "first"\nprint("after")\n  assert false, "second"\n5')
    errs = errors(res.diagnostics)
    assert [(d.code, d.message, d.line, d.col) for d in errs] == [
        ("ASSERT", "first", 1, 1),
        ("ASSERT", "second", 3, 3),
    ]
    assert res.output == ["after"]
    assert res.value == 5


def test_passing_assert_has_no_value():
    res = cellar.Interpreter().run('assert true, "ok"')
    assert errors(res.diagnostics) == []
    assert res.value is None


def test_non_bool_condition_at_assert():
    res = cellar.Interpreter().run('print(0)\nassert 1, "m"')
    errs = errors(res.diagnostics)
    assert [(d.code, d.line, d.col) for d in errs] == [("TYPE_MISMATCH", 2, 1)]
    assert res.output == ["0"]


def test_assert_not_caught_by_attempt():
    res = cellar.Interpreter().run('attempt { assert false, "x"\n1 } catch e { 2 }')
    assert [d.code for d in errors(res.diagnostics)] == ["ASSERT"]
    assert res.value == 1
