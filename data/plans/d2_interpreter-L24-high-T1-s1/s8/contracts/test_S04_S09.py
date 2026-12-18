"""Boundary tests S04 (logical operators) -> S09 (static types)."""
import tally


def check(src):
    return [d for d in tally.Interpreter().check(src) if d.severity == "error"]


def test_and_with_int_reported_statically_at_operator():
    errs = check("1 and true")
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 3)


def test_not_with_str_reported_statically():
    errs = check('not "a"')
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 1)


def test_if_condition_int_reported_at_condition():
    errs = check("if 1 { 2 }")
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 4)


def test_bool_annotation_with_logical_expression():
    res = tally.Interpreter().run("let b: Bool = not true or 1 < 2\nb")
    assert res.value is True


def test_unknown_type_not_reported_statically_but_at_runtime():
    src = "var v = 1\nv and true"
    assert check(src) == []
    res = tally.Interpreter().run(src)
    errs = [d for d in res.diagnostics if d.severity == "error"]
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (2, 3)
