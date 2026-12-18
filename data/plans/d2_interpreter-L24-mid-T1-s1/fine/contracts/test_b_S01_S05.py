"""Boundary tests b_S01_S05: core values/index/builtins <-> lists."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_literal_len_index():
    assert run("[1, 2, 3]").value == [1, 2, 3]
    assert run("len([1, 2, 3])").value == 3
    assert run("[10, 20][1]").value == 20


def test_slices_clamp():
    assert run("[10, 20, 30, 40][1:3]").value == [20, 30]
    assert run("[1, 2, 3][1:10]").value == [2, 3]
    assert run("[1, 2, 3][-5:2]").value == [1, 2]
    assert run("[1, 2, 3][:]").value == [1, 2, 3]
    assert run("[1, 2, 3][2:1]").value == []


def test_string_slice_returns_string():
    assert run('"hello"[1:3]').value == "el"


def test_index_out_of_range_at_bracket():
    assert errs(run("const xs = [1, 2]\nxs[2]").diagnostics) == [("INDEX", 2, 3)]
    assert errs(run("const xs = [1, 2]\nxs[-1]").diagnostics) == [("INDEX", 2, 3)]


def test_concat_and_push():
    assert run("[1] + [2, 3]").value == [1, 2, 3]
    assert run("const a = [1]\nconst b = push(a, 2)\nlen(a) * 10 + len(b)").value == 12


def test_equality_elementwise():
    assert run("[1, [2]] == [1, [2]]").value is True
    assert run("[1] == [1, 2]").value is False


def test_nested_printed_form():
    res = run('print([1, "a\\"b", [true]])')
    assert res.output == ['[1, "a\\"b", [true]]']


def test_no_value_element_after_side_effect():
    res = run("[1, print(2)]")
    assert res.output == ["2"]
    assert errs(res.diagnostics) == [("NO_VALUE", 1, 5)]


def test_nested_python_value():
    assert run("[[1], []]").value == [[1], []]
