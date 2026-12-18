"""Boundary tests S08 (let/var) -> S09 (static types)."""
import tally


def check(src):
    return [d for d in tally.Interpreter().check(src) if d.severity == "error"]


def test_annotated_var_assignment_ok():
    res = tally.Interpreter().run("var x: Int = 1\nx = 2\nx")
    assert res.value == 2


def test_annotated_var_assignment_wrong_type():
    errs = check('var x: Int = 1\nx = "s"\nx')
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (2, 5)


def test_unannotated_var_may_change_type():
    res = tally.Interpreter().run('var x = 1\nx = "s"\nx')
    assert [d for d in res.diagnostics if d.severity == "error"] == []
    assert res.value == "s"


def test_annotated_let_mismatch():
    errs = check('let x: Int = "a"')
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 14)


def test_immutable_reported_for_annotated_let():
    errs = check("let x: Int = 1\nx = 2")
    assert [d.code for d in errs] == ["IMMUTABLE"]
    assert (errs[0].line, errs[0].col) == (2, 1)
