"""Boundary tests R07 (functions) -> R08 (closures)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src):
    return tally.Interpreter().run(src)


def check(src):
    return [(d.code, d.line, d.col) for d in tally.Interpreter().check(src) if d.severity == "error"]


def test_capture_by_reference():
    assert run("const x = 1\nfun read() { x }\nx = 2\nread()").value == 2
    assert run("const x = 1\nfun bump() { x = x + 1 }\nbump()\nbump()\nx").value == 3


def test_per_call_cells():
    src = "fun mk() { const c = 0\n fun inc() { c = c + 1\n c }\n inc }\nconst a = mk()\na()\na()"
    assert run(src).value == 2


def test_shadowed():
    assert check("const x = 1\nif true { const x = 2 }") == [("SHADOWED", 2, 17)]
    assert check("const x = 1\nfun f(x) { x }") == [("SHADOWED", 2, 7)]
    assert check("fun f(a) { const a = 1 }") == [("SHADOWED", 1, 18)]


def test_builtins_do_not_shadow():
    assert check("const len = 1\nlen") == []
