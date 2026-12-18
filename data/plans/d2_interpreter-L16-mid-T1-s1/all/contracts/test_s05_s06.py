"""Boundary tests s05_immutability -> s06_static_types."""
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


def test_annotated_var():
    assert run("var x: Int = 1\nx = 2\nx").value == 2


def test_assign_wrong_type_to_annotated_var():
    assert check('var x: Int = 1\nx = "a"') == [("TYPE_MISMATCH", 2, 5)]


def test_unannotated_var_can_change_type():
    assert run('var x = 1\nx = "a"\nx').value == "a"


def test_immutable_and_type_errors_sorted():
    assert check('let a: Int = true\na = 1') == [("TYPE_MISMATCH", 1, 14), ("IMMUTABLE", 2, 1)]


def test_unknown_type_name():
    assert check("let a: Foo = 1") == [("UNDEFINED", 1, 8)]
