"""Boundary tests s06_static_types -> s07_generic_types."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import cellar  # noqa: E402


def run(src, **kw):
    return cellar.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def check(src):
    return errs(cellar.Interpreter().check(src))


def test_type_model_interface():
    from cellar.types import ListT, is_assignable
    assert is_assignable(ListT("Int"), ListT("Int"))
    assert not is_assignable(ListT("Int"), ListT("Str"))
    assert is_assignable(ListT(None), ListT("Str"))
    assert is_assignable("Int", None)


def test_generic_annotations_ok():
    assert run("let xs: List[Int] = [1, 2]\nlen(xs)").value == 2
    assert run("let ys: List[List[Int]] = [[1], [2, 3]]\nlen(ys)").value == 2
    assert run("let e: List[Str] = []\nlen(e)").value == 0


def test_first_offending_element():
    assert check("let xs: List[Int] = [1, true]") == [("TYPE_MISMATCH", 1, 25)]
    assert check('let xs: List[Int] = [1, "a", true]') == [("TYPE_MISMATCH", 1, 25)]


def test_nested_offending_element():
    assert check('let ys: List[List[Int]] = [[1], [2, "x"]]') == [("TYPE_MISMATCH", 1, 37)]


def test_assign_to_generic_var():
    assert check('var xs: List[Int] = []\nxs = ["a"]') == [("TYPE_MISMATCH", 2, 7)]
