"""Boundary tests b_T01_T06: lists on top of the core."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_literal_index_slice():
    run = cellar.Interpreter().run
    assert run("[1, 2, 3]").value == [1, 2, 3]
    assert run("[10, 20, 30][-1]").value == 30
    assert run("[10, 20, 30, 40][1:3]").value == [20, 30]
    assert run("[10, 20, 30][:-1]").value == [10, 20]
    assert run("[10, 20, 30][5:]").value == []
    assert run('"hello"[1:3]').value == "el"


def test_printed_form_nested_strings():
    res = cellar.Interpreter().run('print([1, "a\\nb", [true]])')
    assert res.output == ['[1, "a\\nb", [true]]']


def test_index_error_position():
    res = cellar.Interpreter().run("const xs = [1, 2]\nxs[2]")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["INDEX"]
    assert (errs[0].line, errs[0].col) == (2, 3)


def test_push_and_concat_are_pure():
    res = cellar.Interpreter().run("const xs = [1]\nconst ys = push(xs, 2)\nprint(xs, ys)\nxs + ys")
    assert res.output == ["[1] [1, 2]"]
    assert res.value == [1, 1, 2]


def test_equality_and_len():
    run = cellar.Interpreter().run
    assert run("[1, [2]] == [1, [2]]").value is True
    assert run("[1, 2] != [1]").value is True
    assert run("len([])").value == 0


def test_left_to_right_elements():
    res = cellar.Interpreter().run("[print(1), print(2)]")
    assert res.output == ["1", "2"]
    assert [d.code for d in errors(res.diagnostics)] == ["NO_VALUE"]
