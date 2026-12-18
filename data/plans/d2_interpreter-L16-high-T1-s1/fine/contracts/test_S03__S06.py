"""Boundary tests S03 (Lists) -> S06 (Loops)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_for_over_list():
    src = "let t = 0\nfor x in [1, 2, 3] { t = t + x }\nt"
    assert run(src).value == 6


def test_for_over_string():
    assert run('for c in "ab" { print(c) }').output == ["a", "b"]


def test_for_over_non_iterable():
    assert errs(run("for x in 5 { print(x) }").diagnostics) == [("TYPE_MISMATCH", 1, 10)]


def test_iterated_variable_reassignment_does_not_change_iteration():
    src = "let xs = [1, 2]\nlet n = 0\nfor x in xs { xs = [9, 9, 9]\nn = n + 1 }\nn"
    assert run(src).value == 2


def test_continue_in_for():
    src = "let t = 0\nfor x in [1, 2, 3] { if x == 2 { continue }\nt = t + x }\nt"
    assert run(src).value == 4
