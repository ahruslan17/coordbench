"""Boundary tests S05 (lists) -> S12 (pattern matching)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_rest_pattern_binds_remaining_list():
    res = run("match [1, 2, 3] { [h, ...rest] => rest, _ => [] }")
    assert errors(res.diagnostics) == []
    assert res.value == [2, 3]


def test_list_pattern_requires_exact_length():
    res = run("match [1] { [a, b] => a + b, [a] => a * 10, _ => 0 }")
    assert errors(res.diagnostics) == []
    assert res.value == 10


def test_literal_pattern_of_other_type_does_not_match():
    res = run('match ["1"] { [1] => "int", [s] => s, _ => "none" }')
    assert errors(res.diagnostics) == []
    assert res.value == "1"


def test_arms_separated_by_newlines():
    res = run("match [] {\n  [x] => 1\n  [] => 2\n  _ => 3\n}")
    assert errors(res.diagnostics) == []
    assert res.value == 2


def test_no_match_at_match_keyword():
    res = run("let v = [1, 2]\n  match v { [a] => a }")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["NO_MATCH"]
    assert (errs[0].line, errs[0].col) == (2, 3)
    warns = [d for d in res.diagnostics if d.code == "NON_EXHAUSTIVE"]
    assert len(warns) == 1 and warns[0].severity == "warning"
    assert (warns[0].line, warns[0].col) == (2, 3)
