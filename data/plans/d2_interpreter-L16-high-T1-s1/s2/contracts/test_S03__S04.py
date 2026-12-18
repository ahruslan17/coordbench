"""Boundary tests S03 (Lists) -> S04 (Static types)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def check(src):
    return tally.Interpreter().check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_bare_list_annotation():
    assert run('let xs: List = [1, "a"]\nlen(xs)').value == 2


def test_list_vs_int():
    assert errs(check("let n: Int = [1]")) == [("TYPE_MISMATCH", 1, 14)]
    assert errs(check("let xs: List = 5")) == [("TYPE_MISMATCH", 1, 16)]


def test_list_ordering_static():
    assert errs(check("[1] < [2]")) == [("TYPE_MISMATCH", 1, 5)]


def test_index_result_inferred():
    assert errs(check('let s: Str = ["a"][0]')) == []
    assert errs(check('let s: Int = "abc"[0]')) == [("TYPE_MISMATCH", 1, 14)]


def test_len_is_int():
    assert run("let n: Int = len([1, 2])\nn").value == 2
