"""Boundary tests S01 -> S06 (lists)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def errors(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_negative_index():
    assert run("[1, 2, 3][-1]").value == 3


def test_index_out_of_range_at_bracket():
    assert errors(run("[1, 2][2]")) == [("INDEX", 1, 7)]


def test_nested_printed_form():
    assert run('print([1, "a", [true]])').output == ['[1, "a", [true]]']


def test_slices_are_clamped():
    assert run("[1, 2, 3][1:10]").value == [2, 3]
    assert run("[1, 2, 3][:-1]").value == [1, 2]
    assert run('"hello"[1:3]').value == "el"


def test_push_and_concat_are_pure():
    assert run("push([1], 2) + [3]").value == [1, 2, 3]
    assert run("let a = [1]\nlet b = push(a, 2)\nlen(a) * 10 + len(b)").value == 12


def test_elements_left_to_right_and_no_value():
    res = run("[print(1), print(2)]")
    assert res.output == ["1"]
    assert errors(res) == [("NO_VALUE", 1, 2)]


def test_equality_and_python_value():
    assert run("[1, [2]] == [1, [2]]").value is True
    assert run("[1] == [1, 2]").value is False
    value = run("[[1], []]").value
    assert value == [[1], []]
    assert type(value) is list
