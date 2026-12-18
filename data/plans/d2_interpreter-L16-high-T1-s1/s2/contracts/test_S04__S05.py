"""Boundary tests S04 (Static types) -> S05 (Generic collection types)."""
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


def test_generic_annotations_parse():
    assert run("let ys: List[List[Int]] = [[1], [2, 3]]\nlen(ys)").value == 2


def test_bad_type_argument_count():
    assert errs(check("let x: List[Int, Str] = []")) == [("SYNTAX", 1, 12)]
    assert errs(check("let x: Int[Str] = 1")) == [("SYNTAX", 1, 11)]


def test_variable_of_other_list_type():
    src = 'let a: List[Str] = ["x"]\nlet b: List[Int] = a\nlen(b)'
    assert errs(check(src)) == [("TYPE_MISMATCH", 2, 20)]


def test_generic_conforms_to_bare_list():
    assert errs(check("let a: List[Int] = [1]\nlet b: List = a\nlen(b)")) == []


def test_index_of_generic():
    assert errs(check("let a: List[Int] = [1]\nlet s: Str = a[0]")) == [("TYPE_MISMATCH", 2, 14)]
