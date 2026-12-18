"""Boundary tests S03 (Lists) -> S10 (Sorting)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_sort_returns_new_list():
    assert run("let xs = [3, 1, 2]\nlet ys = sort(xs)\nxs").value == [3, 1, 2]
    assert run("sort([3, 1, 2])").value == [1, 2, 3]


def test_strings_by_code_points():
    assert run('sort(["b", "B", "a"])').value == ["B", "a", "b"]


def test_empty():
    assert run("sort([])").value == []


def test_unsortable():
    assert errs(run("sort(5)").diagnostics) == [("TYPE_MISMATCH", 1, 1)]
    assert errs(run("sort([[1], [2]])").diagnostics) == [("TYPE_MISMATCH", 1, 1)]
    assert errs(run('let x = 1\nsort([1, "a"])').diagnostics) == [("TYPE_MISMATCH", 2, 1)]


def test_arity():
    assert errs(run("sort()").diagnostics) == [("ARITY", 1, 5)]
