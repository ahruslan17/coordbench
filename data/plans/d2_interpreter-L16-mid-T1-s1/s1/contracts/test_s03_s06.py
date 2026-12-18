"""Boundary tests s03_logical -> s06_static_types."""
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


def test_logical_result_is_bool_type():
    assert run("let b: Bool = true and not false\nb").value is True
    assert check("let i: Int = true or false") == [("TYPE_MISMATCH", 1, 14)]


def test_static_non_bool_operand_at_operator():
    assert check("let x = 1 and true") == [("TYPE_MISMATCH", 1, 11)]
    assert check("let x = true or 2") == [("TYPE_MISMATCH", 1, 14)]
    assert check("let x = not 3") == [("TYPE_MISMATCH", 1, 9)]


def test_if_condition_statically_not_bool():
    assert check("if 1 { 2 }") == [("TYPE_MISMATCH", 1, 4)]


def test_short_circuit_still_runtime():
    assert run("false and 1 / 0 == 1").value is False
