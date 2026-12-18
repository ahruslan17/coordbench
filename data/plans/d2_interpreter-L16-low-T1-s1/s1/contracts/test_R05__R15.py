"""Boundary tests R05 (records) -> R15 (host functions)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def errs(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_record_roundtrip_keeps_order():
    i = tally.Interpreter()
    i.register_host("addz", lambda r: {**r, "z": 0}, "(Rec) -> Rec")
    res = i.run("addz({| b: 1, a: 2 |})")
    assert list(res.value.items()) == [("b", 1), ("a", 2), ("z", 0)]
    assert i.run("addz({| a: 1 |}).z").value == 0


def test_bad_record_key_is_host_error():
    i = tally.Interpreter()
    i.register_host("bad", lambda: {1: 2}, "() -> Rec")
    assert errs(i.run("bad()")) == [("HOST_ERROR", 1, 4)]


def test_type_mismatch_for_non_record():
    i = tally.Interpreter()
    i.register_host("keys", lambda r: len(r), "(Rec) -> Int")
    assert errs(i.run("keys([1])")) == [("TYPE_MISMATCH", 1, 5)]
