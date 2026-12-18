"""Boundary tests b_T06_T10: list patterns."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_exact_list_pattern():
    src = "case [1, 2] {\n  [a] => a\n  [a, b] => a + b\n  _ => 0\n}"
    assert cellar.Interpreter().run(src).value == 3


def test_rest_pattern():
    src = "case [1, 2, 3] { [h, ...t] => len(t) * 10 + h, _ => 0 }"
    assert cellar.Interpreter().run(src).value == 21
    src = "case [7] { [h, ...t] => t, _ => [0] }"
    assert cellar.Interpreter().run(src).value == []


def test_non_list_does_not_match_list_pattern():
    assert cellar.Interpreter().run("case 5 { [x] => x, _ => -1 }").value == -1


def test_non_exhaustive_static():
    diags = cellar.Interpreter().check("const v = [1]\ncase v { [x] => x }")
    errs = errors(diags)
    assert [d.code for d in errs] == ["NON_EXHAUSTIVE"]
    assert (errs[0].line, errs[0].col) == (2, 1)
