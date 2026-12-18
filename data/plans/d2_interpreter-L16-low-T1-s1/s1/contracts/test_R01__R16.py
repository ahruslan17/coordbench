"""Boundary tests R01 (core) -> R16 (assertions)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src):
    return tally.Interpreter().run(src)


def test_pass_and_fail():
    res = run('assert 1 < 2, "ok"')
    assert res.diagnostics == [] and res.value is None
    res = run('assert false, "boom"')
    [d] = res.diagnostics
    assert (d.code, d.message, d.line, d.col, d.severity) == ("ASSERT", "boom", 1, 1, "error")


def test_execution_continues_and_value_kept():
    res = run('assert false, "a"\nassert false, "b"\nprint(1)\n5')
    assert res.output == ["1"]
    assert res.value == 5
    assert [(d.code, d.message, d.line) for d in res.diagnostics] == [("ASSERT", "a", 1), ("ASSERT", "b", 2)]


def test_non_bool_condition():
    [d] = run('assert 1, "m"').diagnostics
    assert (d.code, d.line, d.col) == ("TYPE_MISMATCH", 1, 1)


def test_check_does_not_evaluate():
    assert tally.Interpreter().check('assert false, "x"') == []
