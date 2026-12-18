"""Boundary tests R09 (exceptions) -> R16 (assertions)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src):
    return tally.Interpreter().run(src)


def test_assert_message_has_no_stack():
    res = run('fun f() { assert false, "in f" }\nf()')
    [d] = res.diagnostics
    assert (d.code, d.message, d.line, d.col) == ("ASSERT", "in f", 1, 11)


def test_failed_assert_not_caught():
    res = run('attempt { assert false, "x" } rescue e { print("rescued") }')
    assert res.output == []
    assert [d.code for d in res.diagnostics] == ["ASSERT"]


def test_non_bool_assert_is_catchable_error():
    assert run('attempt { assert 1, "m" } rescue e { e.code }').value == "TYPE_MISMATCH"
    [d] = run('assert 1, "m"').diagnostics
    assert "main@1:1" in d.message
