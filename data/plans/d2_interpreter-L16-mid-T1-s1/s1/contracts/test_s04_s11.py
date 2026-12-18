"""Boundary tests s04_lists -> s11_string_functions."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import cellar  # noqa: E402


def run(src, **kw):
    return cellar.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_case_functions():
    assert run('upper("añb")').value == "AÑB"
    assert run('lower("ÄB")').value == "äb"
    assert run('trim(" \\t a b \\n")').value == "a b"


def test_split_keeps_empty_fields_returns_list():
    assert run('split("", ",")').value == [""]
    assert run('split("a,,b", ",")').value == ["a", "", "b"]
    assert run('len(split("a,b,c", ","))').value == 3


def test_join_and_replace():
    assert run('join(["a", "b"], "-")').value == "a-b"
    assert run('join([], "-")').value == ""
    assert run('replace("aaa", "aa", "b")').value == "ba"


def test_arg_errors_at_paren():
    assert errs(run('split("a", "")').diagnostics) == [("ARG", 1, 6)]
    assert errs(run('replace("a", "", "x")').diagnostics) == [("ARG", 1, 8)]


def test_type_errors_at_paren():
    assert errs(run('join([1, 2], ",")').diagnostics) == [("TYPE_MISMATCH", 1, 5)]
    assert errs(run("upper(1)").diagnostics) == [("TYPE_MISMATCH", 1, 6)]


def test_size_limit():
    src = 'let s = join(["a"], "")\nreplace("' + "a" * 60000 + '", "a", "bb")'
    res = run(src)
    assert [d.code for d in res.diagnostics if d.severity == "error"] == ["SIZE_LIMIT"]
