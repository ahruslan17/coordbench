"""Boundary tests R09 (exceptions) -> R15 (host functions)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def boom(v):
    raise ValueError("secret-python-text")


def make():
    i = tally.Interpreter()
    i.register_host("boom", boom, "(Int) -> Int")
    return i


def test_host_error_not_traced_and_hidden():
    res = make().run("fun f() { boom(1) }\nf()")
    [d] = [d for d in res.diagnostics if d.severity == "error"]
    assert (d.code, d.line, d.col) == ("HOST_ERROR", 1, 15)
    assert "f@1:15 <- main@2:2" in d.message
    assert "boom@" not in d.message
    assert "secret-python-text" not in d.message and "ValueError" not in d.message


def test_host_error_catchable():
    assert make().run("attempt { boom(1) } rescue e { e.code }").value == "HOST_ERROR"
