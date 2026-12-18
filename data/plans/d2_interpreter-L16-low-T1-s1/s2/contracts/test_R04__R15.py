"""Boundary tests R04 (lists) -> R15 (host functions)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def errs(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_list_roundtrip():
    i = tally.Interpreter()
    i.register_host("rev", lambda xs: list(reversed(xs)), "(List) -> List")
    assert i.run('rev([1, "a", [2]])').value == [[2], "a", 1]


def test_host_cannot_mutate_program_list():
    i = tally.Interpreter()

    def mut(xs):
        xs.append(99)
        return len(xs)

    i.register_host("mut", mut, "(List) -> Int")
    assert i.run("const a = [1]\nmut(a)\nlen(a)").value == 1


def test_bad_element_is_host_error():
    i = tally.Interpreter()
    i.register_host("bad", lambda: [object()], "() -> List")
    assert errs(i.run("bad()")) == [("HOST_ERROR", 1, 4)]
