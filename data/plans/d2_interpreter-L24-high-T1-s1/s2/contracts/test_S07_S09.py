"""Boundary tests S07 (nil) -> S09 (static types)."""
import tally


def check(src):
    return [d for d in tally.Interpreter().check(src) if d.severity == "error"]


def test_nil_is_not_int():
    errs = check("let n: Int = nil")
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 14)


def test_nil_annotation():
    res = tally.Interpreter().run("let n: Nil = nil\nn ?? 1")
    assert res.value == 1


def test_coalesce_with_nil_left_has_right_type():
    res = tally.Interpreter().run("let x: Int = nil ?? 3\nx")
    assert [d for d in res.diagnostics if d.severity == "error"] == []
    assert res.value == 3


def test_nil_compared_with_int_is_mismatch_at_operator():
    errs = check("nil == 1")
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 5)


def test_nil_access_stays_runtime():
    src = "let r = nil\nr.a"
    assert check(src) == []
    res = tally.Interpreter().run(src)
    assert [d.code for d in res.diagnostics if d.severity == "error"] == ["NIL_ACCESS"]
