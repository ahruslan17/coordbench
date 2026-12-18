"""Boundary tests S05 (lists) -> S09 (static types)."""
import tally


def check(src):
    return [d for d in tally.Interpreter().check(src) if d.severity == "error"]


def test_bare_list_accepts_mixed_elements():
    res = tally.Interpreter().run('let xs: List = [1, "a"]\nlen(xs)')
    assert [d for d in res.diagnostics if d.severity == "error"] == []
    assert res.value == 2


def test_non_list_initializer_is_mismatch_at_initializer():
    errs = check("let xs: List = 5")
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 16)


def test_len_is_int():
    res = tally.Interpreter().run("let n: Int = len([1, 2])\nn")
    assert res.value == 2


def test_list_plus_int_reported_statically():
    errs = check("[1] + 1")
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 5)


def test_index_result_not_statically_checked():
    src = 'let xs = [1, "a"]\nlet n: Int = xs[1]'
    assert check(src) == []
    res = tally.Interpreter().run(src)
    assert [d.code for d in res.diagnostics if d.severity == "error"] == ["TYPE_MISMATCH"]
