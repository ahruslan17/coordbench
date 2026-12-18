"""Boundary tests b_T06_T22: list inputs."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def test_list_input():
    res = cellar.Interpreter().run("print(xs)\nlen(xs) + xs[-1]", inputs={"xs": [1, 2, 3]})
    assert res.output == ["[1, 2, 3]"]
    assert res.value == 6


def test_nested_list_input_roundtrip():
    res = cellar.Interpreter().run("xs", inputs={"xs": [["a"], [True, 2]]})
    assert res.value == [["a"], [True, 2]]


def test_bad_element_rejected():
    res = cellar.Interpreter().run("1", inputs={"xs": [1, None]})
    assert [d.code for d in res.diagnostics] == ["INPUT"]


def test_tuple_rejected():
    res = cellar.Interpreter().run("1", inputs={"xs": (1, 2)})
    assert [d.code for d in res.diagnostics] == ["INPUT"]
