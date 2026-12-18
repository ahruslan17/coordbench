"""Boundary tests s01_core_strings -> s03_logical."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import cellar  # noqa: E402


def run(src, **kw):
    return cellar.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_basic_values():
    assert run("true and false").value is False
    assert run("true or false").value is True
    assert run("not false").value is True


def test_precedence_and_over_or():
    assert run("true or false and false").value is True
    assert run("false and true or true").value is True


def test_not_binds_tighter_than_comparison():
    # (not 1) == 2 -> TYPE_MISMATCH at `not` (runtime after s03, static after s06)
    res = run("not 1 == 2")
    assert errs(res.diagnostics) == [("TYPE_MISMATCH", 1, 1)]
    assert run("not (1 < 2)").value is False
    assert run("not 1 < 2 or true").value is None  # (not 1) fails first


def test_short_circuit_skips_right_operand():
    assert run("false and 1 / 0 == 1").value is False
    assert run("true or 1 / 0 == 1").value is True
    res = run('false and print("x") == 1')
    assert res.output == []


def test_non_bool_operand_runtime_error_at_operator():
    # runtime after s03; reported statically at the same place after s06
    res = run("print(1)\nlen(\"ab\") == 2 and len(\"a\")")
    assert res.value is None
    assert errs(res.diagnostics)[-1] == ("TYPE_MISMATCH", 2, 16)


def test_not_non_bool_error_at_not():
    res = run("not len(\"a\")")
    assert errs(res.diagnostics) == [("TYPE_MISMATCH", 1, 1)]


def test_logical_ast_node_exists():
    from cellar import ast
    assert hasattr(ast, "Logical")
