"""Boundary tests S07 (nil / records) -> S12 (pattern matching)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_nil_pattern():
    assert run("match nil { nil => 1, _ => 2 }").value == 1
    assert run("match 0 { nil => 1, _ => 2 }").value == 2


def test_record_pattern_allows_extra_fields_and_binds():
    res = run("match {| a: 1, b: 2, c: 3 |} { {| a: 1, b |} => b, _ => 0 }")
    assert errors(res.diagnostics) == []
    assert res.value == 2


def test_record_pattern_does_not_match_nil_or_missing_field():
    res = run("match nil { {| a |} => a, _ => 9 }")
    assert errors(res.diagnostics) == []
    assert res.value == 9
    res = run("match {| b: 1 |} { {| a |} => a, _ => 8 }")
    assert errors(res.diagnostics) == []
    assert res.value == 8


def test_bool_arms_are_exhaustive():
    res = run("match 1 < 2 { true => 1, false => 0 }")
    assert res.value == 1
    assert [d for d in res.diagnostics if d.code == "NON_EXHAUSTIVE"] == []


def test_binding_not_visible_outside_arm():
    diags = tally.Interpreter().check("let v = match 1 { n => n }\nn")
    errs = errors(diags)
    assert [d.code for d in errs] == ["UNDEFINED"]
    assert (errs[0].line, errs[0].col) == (2, 1)
