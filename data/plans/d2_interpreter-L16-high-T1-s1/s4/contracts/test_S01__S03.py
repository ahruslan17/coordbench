"""Boundary tests S01 (core) -> S03 (Lists)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_python_value_is_list():
    v = run("[1, [2, 3]]").value
    assert v == [1, [2, 3]] and isinstance(v, list) and isinstance(v[1], list)


def test_negative_index_and_out_of_range():
    assert run("[1, 2, 3][-1]").value == 3
    assert errs(run("[1][1]").diagnostics) == [("INDEX", 1, 4)]


def test_slices_clamp():
    assert run("[10, 20, 30, 40][1:3]").value == [20, 30]
    assert run("[1, 2][:10]").value == [1, 2]
    assert run("[1, 2][5:]").value == []


def test_nested_printed_form_quotes_strings():
    assert run('print(["a", [1], "q\\""])').output == ['["a", [1], "q\\""]']


def test_push_returns_new_list():
    r = run("let xs = [1]\nlet ys = push(xs, 2)\nprint(xs, ys)")
    assert r.output == ["[1] [1, 2]"]


def test_multiline_literal():
    assert run("[1,\n 2]").value == [1, 2]


def test_size_limit():
    src = "[" + ", ".join(["0"] * 10001) + "]"
    assert errs(run(src).diagnostics) == [("SIZE_LIMIT", 1, 1)]
    ok = "len([" + ", ".join(["0"] * 10000) + "])"
    assert run(ok).value == 10000
