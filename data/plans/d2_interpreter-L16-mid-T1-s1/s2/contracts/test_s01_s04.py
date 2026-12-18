"""Boundary tests s01_core_strings -> s04_lists."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import cellar  # noqa: E402


def run(src, **kw):
    return cellar.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_literal_len_slice_concat_push():
    assert run("[1, 2, 3]").value == [1, 2, 3]
    assert run("[]").value == []
    assert run("len([1, 2, 3])").value == 3
    assert run("[10, 20, 30, 40][1:3]").value == [20, 30]
    assert run("[10, 20, 30][:2]").value == [10, 20]
    assert run("[10, 20, 30][1:]").value == [20, 30]
    assert run("[10, 20, 30][-5:99]").value == [10, 20, 30]
    assert run("[1] + [2, 3]").value == [1, 2, 3]
    assert run("push([1], 2)").value == [1, 2]


def test_lists_are_immutable_values():
    res = run("let a = [1]\nlet b = push(a, 2)\nprint(a, b)")
    assert res.output == ["[1] [1, 2]"]


def test_printed_form_nested_strings_quoted():
    res = run('print(["a", "b\\n"], "c")')
    assert res.output == ['["a", "b\\n"] c']


def test_index_errors_at_bracket():
    res = run("[1, 2][2]")
    assert errs(res.diagnostics) == [("INDEX", 1, 7)]
    res = run("[1, 2][-1]")
    assert errs(res.diagnostics) == [("INDEX", 1, 7)]


def test_string_index_error_at_bracket():
    res = run('"abc"[3]')
    assert errs(res.diagnostics) == [("INDEX", 1, 6)]


def test_equality_elementwise():
    assert run("[1, 2] == [1, 2]").value is True
    assert run("[1, 2] != [1, 3]").value is True
    assert run("[1] == [1, 2]").value is False


def test_python_value_is_list():
    v = run('[[1], ["x"]]').value
    assert v == [[1], ["x"]] and isinstance(v, list) and isinstance(v[0], list)


def test_newlines_inside_brackets():
    assert run("[1,\n 2,\n 3]").value == [1, 2, 3]


def test_size_limit_never_raises():
    res = run('let s = "' + "a" * 100001 + '"\ns')
    assert res.value is None
    assert [d.code for d in res.diagnostics if d.severity == "error"] == ["SIZE_LIMIT"]
