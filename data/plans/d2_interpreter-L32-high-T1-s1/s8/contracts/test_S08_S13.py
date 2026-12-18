"""Boundary tests S08 -> S13 (nil and record patterns)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def errors(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_nil_pattern():
    assert run("switch nil { nil => 1, _ => 2 }").value == 1


def test_record_pattern_with_bare_field():
    assert run("switch {| a: 1, b: 2 |} { {| a: 1, b |} => b, _ => 0 }").value == 2


def test_record_pattern_allows_extra_fields():
    src = "switch {| a: 2, z: 0 |} { {| a: 1 |} => 1, {| a, ... |} => a * 10, _ => 0 }"
    assert run(src).value == 20


def test_bool_arms_exhaustive_but_no_match_at_runtime():
    assert errors(knob.Interpreter().check("switch true { true => 1, false => 0 }")) == []
    assert errors(run("switch 5 { true => 1, false => 0 }").diagnostics) == [("NO_MATCH", 1, 1)]


def test_only_last_arm_counts():
    assert errors(knob.Interpreter().check("switch 1 { _ => 0, 1 => 1 }")) == [("NON_EXHAUSTIVE", 1, 1)]
