"""Boundary tests R01 (core) -> R05 (records)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src):
    return tally.Interpreter().run(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_field_and_with():
    assert run("const rec = {| a: 1, b: 2 |}\nrec.a").value == 1
    assert run('with({| a: 1 |}, "a", 9).a').value == 9
    assert list(run('with({| b: 1 |}, "a", 2)').value.keys()) == ["b", "a"]


def test_missing_field_at_name():
    assert errs(run("const r = {| a: 1 |}\nr.b").diagnostics) == [("FIELD", 2, 3)]


def test_duplicate_field_static():
    assert errs(tally.Interpreter().check("{| a: 1, a: 2 |}")) == [("REDECLARED", 1, 10)]


def test_equality_ignores_order_and_printing():
    assert run("{| a: 1, b: 2 |} == {| b: 2, a: 1 |}").value is True
    assert run('print({| a: 1, b: "x" |}, {| |})').output == ['{a: 1, b: "x"} {}']


def test_python_value_is_dict():
    assert run("{| |}").value == {}
