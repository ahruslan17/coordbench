"""Boundary tests S05 (lists) -> S24 (inputs)."""
import tally


def test_list_input():
    res = tally.Interpreter().run("len(xs) + xs[-1]", inputs={"xs": [1, 2, 3]})
    assert res.value == 6


def test_nested_list_input():
    res = tally.Interpreter().run("xs[1][0]", inputs={"xs": [["a"], ["b", "c"]]})
    assert res.value == "b"


def test_list_with_bad_element_rejected():
    res = tally.Interpreter().run("1", inputs={"xs": [1, object()]})
    assert [d.code for d in res.diagnostics] == ["INPUT"]
    assert res.diagnostics[0].file == "<inputs>"


def test_tuple_rejected():
    res = tally.Interpreter().run("1", inputs={"xs": (1, 2)})
    assert [d.code for d in res.diagnostics] == ["INPUT"]


def test_input_list_returned_unchanged():
    data = [1, 2]
    res = tally.Interpreter().run("push(xs, 3)", inputs={"xs": data})
    assert res.value == [1, 2, 3]
    assert data == [1, 2]
