"""Boundary tests R06 (nil) -> R15 (host functions)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def errs(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_nil_result():
    i = tally.Interpreter()
    i.register_host("nothing", lambda: None, "() -> Nil")
    assert i.run("nothing() ?? 4").value == 4


def test_none_for_int_is_host_error():
    i = tally.Interpreter()
    i.register_host("f", lambda: None, "() -> Int")
    assert errs(i.run("f()")) == [("HOST_ERROR", 1, 2)]


def test_nil_argument():
    i = tally.Interpreter()
    i.register_host("isnil", lambda v: v is None, "(Nil) -> Bool")
    assert i.run("isnil(nil)").value is True
    assert errs(i.run("isnil(1)")) == [("TYPE_MISMATCH", 1, 6)]
