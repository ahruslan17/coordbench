"""Boundary tests R01 (core) -> R06 (nil, ??)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src):
    return tally.Interpreter().run(src)


def errs(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_coalesce_precedence_and_assoc():
    assert run("nil ?? 1 + 2").value == 3
    assert run("nil ?? nil ?? 4").value == 4
    assert run("1 ?? 2").value == 1


def test_coalesce_short_circuit():
    assert run("1 ?? print(\"x\")").output == []


def test_nil_index_and_call():
    assert errs(run("const n = nil\nn[0]")) == [("NIL_ACCESS", 2, 2)]
    assert errs(run("const n = nil\nn()")) == [("NIL_ACCESS", 2, 2)]


def test_no_value_is_not_nil():
    assert errs(run("if false { 1 } ?? 2")) == [("NO_VALUE", 1, 1)]


def test_nil_value_and_equality():
    assert run("nil").value is None
    assert run("nil == nil").value is True
