"""Boundary tests b_T09_T10: record patterns, NO_MATCH, NON_EXHAUSTIVE."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_record_pattern_allows_extra_fields():
    src = 'case {| a: 1, b: 2 |} { {| a: x |} => x * 10, _ => 0 }'
    assert cellar.Interpreter().run(src).value == 10


def test_record_pattern_missing_field_falls_through():
    src = 'case {| b: 2 |} { {| a: x |} => x, _ => 99 }'
    assert cellar.Interpreter().run(src).value == 99


def test_bool_arms_are_exhaustive():
    src = "const b = 1 < 2\ncase b { true => 1, false => 0 }"
    diags = cellar.Interpreter().check(src)
    assert errors(diags) == []


def test_no_match_is_catchable():
    src = "fun f(v) { case v { true => 1, false => 0 } }\nattempt { f(3) } catch e { e.code }"
    assert cellar.Interpreter().run(src).value == "NO_MATCH"


def test_no_match_uncaught_position():
    res = cellar.Interpreter().run("fun f(v) {\n  case v { true => 1, false => 0 }\n}\nf(3)")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["NO_MATCH"]
    assert (errs[0].line, errs[0].col) == (2, 3)


def test_bindings_scoped_to_arm():
    errs = errors(cellar.Interpreter().check("case 1 { n => n, _ => n }"))
    assert [d.code for d in errs] == ["UNDEFINED"]
