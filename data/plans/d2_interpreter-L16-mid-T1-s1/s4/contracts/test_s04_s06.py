"""Boundary tests s04_lists -> s06_static_types."""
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


def test_bare_list_annotation_accepts_any_list():
    assert run('let xs: List = [1, "a"]\nlen(xs)').value == 2


def test_list_annotation_mismatch():
    assert check("let xs: List = 5") == [("TYPE_MISMATCH", 1, 16)]
    assert check("let n: Int = [1]") == [("TYPE_MISMATCH", 1, 14)]


def test_builtin_ret_type_used():
    assert run("let n: Int = len([1, 2])\nn").value == 2
    assert check('let s: Str = len([1])') == [("TYPE_MISMATCH", 1, 14)]


def test_list_plus_int_static_at_operator():
    assert check("let a = [1] + 2") == [("TYPE_MISMATCH", 1, 13)]


def test_index_errors_stay_runtime():
    res = run("let xs = [1]\nxs[5]")
    assert errs(res.diagnostics) == [("INDEX", 2, 3)]
