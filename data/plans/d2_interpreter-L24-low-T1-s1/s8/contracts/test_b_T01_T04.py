"""Boundary tests b_T01_T04: logical operators."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_precedence_and_binds_tighter_than_or():
    assert cellar.Interpreter().run("true or false and false").value is True
    assert cellar.Interpreter().run("not (1 == 2) or false").value is True


def test_comparison_inside_logical():
    assert cellar.Interpreter().run("1 < 2 and 3 > 2").value is True


def test_short_circuit_skips_side_effects():
    res = cellar.Interpreter().run("false and print(1) == print(2)")
    assert res.output == []
    assert res.value is False
    res = cellar.Interpreter().run("true or print(1) == print(2)")
    assert res.output == []
    assert res.value is True


def test_non_bool_operand_is_type_mismatch_at_operator():
    res = cellar.Interpreter().run("const a = 1\nprint(a)\na and true")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    # Reported at runtime (T04) or statically once T16 exists: same code, same position.
    assert (errs[0].line, errs[0].col) == (3, 3)
    assert res.value is None


def test_not():
    assert cellar.Interpreter().run("not false").value is True
    assert cellar.Interpreter().run("not (1 < 2)").value is False
