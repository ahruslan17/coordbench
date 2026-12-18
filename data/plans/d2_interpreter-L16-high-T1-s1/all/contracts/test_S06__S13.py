"""Boundary tests S06 (Loops) -> S13 (Warnings)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def warns(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "warning"]


def test_unreachable_after_break():
    src = "let i = 0\nwhile i < 3 { i = i + 1\nbreak\nprint(i)\nprint(2) }"
    assert warns(tally.Interpreter().check(src)) == [("UNREACHABLE", 4, 1)]


def test_unreachable_after_continue():
    src = "for x in [1] { continue\nprint(x) }"
    assert warns(tally.Interpreter().check(src)) == [("UNREACHABLE", 2, 1)]


def test_loop_variable_not_unused():
    assert warns(tally.Interpreter().check("for x in [1] { print(1) }")) == []


def test_let_in_loop_body_unused():
    assert warns(tally.Interpreter().check("for x in [1] { let y = x }")) == [("UNUSED_VAR", 1, 20)]
