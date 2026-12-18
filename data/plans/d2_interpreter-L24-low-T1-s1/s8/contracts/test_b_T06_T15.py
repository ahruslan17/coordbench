"""Boundary tests b_T06_T15: sort over list values."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_sort_returns_new_list():
    res = cellar.Interpreter().run("const xs = [3, 1, 2]\nconst ys = sort(xs)\nprint(xs, ys)\nys")
    assert res.output == ["[3, 1, 2] [1, 2, 3]"]
    assert res.value == [1, 2, 3]


def test_strings_by_code_points():
    assert cellar.Interpreter().run('sort(["b", "B", "a"])').value == ["B", "a", "b"]


def test_empty_list():
    assert cellar.Interpreter().run("sort([])").value == []


def test_non_list_is_type_mismatch():
    res = cellar.Interpreter().run("sort(5)")
    assert [d.code for d in errors(res.diagnostics)] == ["TYPE_MISMATCH"]
