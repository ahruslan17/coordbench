"""Boundary tests b_T08_T15: sort with a key function."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_key_function_and_stability():
    src = "fun k(p) { p[0] }\nsort([[2, 1], [1, 2], [2, 0], [1, 9]], k)"
    assert cellar.Interpreter().run(src).value == [[1, 2], [1, 9], [2, 1], [2, 0]]


def test_key_called_once_per_element_in_order():
    src = "fun k(x) {\n  print(x)\n  0 - x\n}\nsort([1, 3, 2], k)"
    res = cellar.Interpreter().run(src)
    assert res.output == ["1", "3", "2"]
    assert res.value == [3, 2, 1]


def test_builtin_as_key():
    assert cellar.Interpreter().run('sort(["ccc", "a", "bb"], len)').value == ["a", "bb", "ccc"]


def test_error_inside_key_propagates():
    src = "fun k(x) { 10 / x }\nsort([1, 0], k)"
    res = cellar.Interpreter().run(src)
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["DIV_ZERO"]
    assert (errs[0].line, errs[0].col) == (1, 15)
