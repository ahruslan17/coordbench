"""Boundary tests S03 (Lists) -> S05 (Generic collection types)."""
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


def test_first_offending_element():
    assert errs(check("let xs: List[Int] = [1, true]")) == [("TYPE_MISMATCH", 1, 25)]
    assert errs(check('let xs: List[Int] = [1, "a", true]')) == [("TYPE_MISMATCH", 1, 25)]


def test_nested_innermost_element():
    assert errs(check('let ys: List[List[Int]] = [[1], ["a"]]')) == [("TYPE_MISMATCH", 1, 34)]


def test_empty_literal_fits():
    assert errs(check("let e: List[Str] = []")) == []
    assert run("let e: List[List[Int]] = [[]]\nlen(e)").value == 1


def test_runtime_element_check():
    # `a` is reassigned, so its static type is unknown: the check happens at run time
    src = 'let a = [1]\na = [1, "a"]\nlet xs: List[Int] = a\nlen(xs)'
    r = run(src)
    assert errs(r.diagnostics) == [("TYPE_MISMATCH", 3, 21)]
    assert r.value is None
