"""Boundary tests R01 (resolver) -> R14 (constant folding)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def check(src):
    return [(d.code, d.line, d.col) for d in tally.Interpreter().check(src) if d.severity == "error"]


def test_examples():
    assert check("1 / 0") == [("DIV_ZERO", 1, 3)]
    assert check("9223372036854775807 + 1") == [("OVERFLOW", 1, 21)]
    assert check("const z = 0\n10 / z") == []


def test_only_innermost_failure():
    assert check("1 + 2 * (3 / (1 - 1))") == [("DIV_ZERO", 1, 12)]


def test_min_boundaries():
    assert check("-9223372036854775807 - 1") == []
    assert check("-9223372036854775807 - 2") == [("OVERFLOW", 1, 22)]
    assert check("(-9223372036854775807 - 1) % -1") == []
    assert check("(-9223372036854775807 - 1) / -1") == [("OVERFLOW", 1, 28)]


def test_inside_function_and_run_blocks():
    assert check("fun f() { 5 % 0 }") == [("DIV_ZERO", 1, 13)]
    res = tally.Interpreter().run('print(1)\n1 / 0')
    assert res.output == [] and res.value is None
