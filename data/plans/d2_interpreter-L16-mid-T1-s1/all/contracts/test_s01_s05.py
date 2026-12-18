"""Boundary tests s01_core_strings -> s05_immutability."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import cellar  # noqa: E402


def run(src, **kw):
    return cellar.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_var_is_mutable():
    assert run("var x = 1\nx = 2\nx").value == 2


def test_let_is_immutable_static():
    diags = cellar.Interpreter().check("let x = 1\nx = 2")
    assert errs(diags) == [("IMMUTABLE", 2, 1)]


def test_run_does_not_execute_on_immutable():
    res = run('print("a")\nlet x = 1\nx = 2')
    assert res.output == [] and res.value is None
    assert errs(res.diagnostics) == [("IMMUTABLE", 3, 1)]


def test_builtin_name_assignment_is_immutable():
    assert errs(cellar.Interpreter().check("print = 1")) == [("IMMUTABLE", 1, 1)]


def test_undefined_vs_immutable_sorted():
    diags = cellar.Interpreter().check("let a = 1\ny = 3\na = 2")
    assert errs(diags) == [("UNDEFINED", 2, 1), ("IMMUTABLE", 3, 1)]


def test_var_redeclared_same_scope():
    diags = cellar.Interpreter().check("var a = 1\nvar a = 2")
    assert errs(diags) == [("REDECLARED", 2, 5)]


def test_assignment_in_inner_block_reaches_outer_var():
    assert run("var x = 1\nif true { x = 5 }\nx").value == 5
