"""Boundary tests b_S07_S11: nil/record values <-> literal and record patterns."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def test_nil_pattern():
    assert run('switch nil { nil => "n", _ => "x" }').value == "n"


def test_nil_does_not_match_int_literal():
    assert run("switch nil { 1 => 1, _ => 2 }").value == 2


def test_record_pattern_with_binding():
    assert run("switch {| a: 1, b: 2 |} { {| a: 1, b |} => b, _ => 0 }").value == 2


def test_record_pattern_allows_extra_fields():
    assert run("switch {| a: 1, b: 2 |} { {| a: x |} => x, _ => 0 }").value == 1


def test_record_pattern_missing_field():
    assert run("switch {| a: 1 |} { {| b |} => 1, _ => 2 }").value == 2


def test_record_pattern_with_ellipsis():
    assert run('switch {| a: 1, c: 3 |} { {| a: 1, ... |} => "y", _ => "n" }').value == "y"


def test_bool_arms_are_exhaustive():
    assert check("const b = true\nswitch b { true => 1, false => 0 }") == []


def test_non_exhaustive_warning_does_not_block_run():
    diags = check("switch 1 { 1 => 2 }")
    assert [(d.code, d.severity, d.line, d.col) for d in diags] == [("NON_EXHAUSTIVE", "warning", 1, 1)]
    res = run("switch 1 { 1 => 2 }")
    assert res.value == 2
    assert [d.code for d in res.diagnostics] == ["NON_EXHAUSTIVE"]
