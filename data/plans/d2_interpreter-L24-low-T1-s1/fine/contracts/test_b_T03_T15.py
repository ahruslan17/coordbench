"""Boundary tests b_T03_T15: sort mixes Int and Dec numerically."""
import pathlib
import sys
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_int_and_dec_sort_numerically():
    res = cellar.Interpreter().run("sort([2, 1.50, 1, 0.5])")
    assert res.value == [Decimal("0.5"), 1, Decimal("1.50"), 2]
    assert str(res.value[2]) == "1.50"


def test_print_keeps_scale():
    res = cellar.Interpreter().run("print(sort([3, 2.10]))")
    assert res.output == ["[2.10, 3]"]


def test_number_and_string_mix_is_type_mismatch_at_sort():
    res = cellar.Interpreter().run('const xs = [1, "a"]\nprint(len(xs))\n  sort(xs)')
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (3, 3)
