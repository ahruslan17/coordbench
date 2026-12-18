"""Boundary tests S06 -> S13 (list patterns)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def test_rest_pattern():
    assert run("switch [1, 2, 3] { [a, ...rest] => len(rest), _ => 0 }").value == 2


def test_exact_length_list_patterns():
    assert run("switch [1] { [] => 0, [x] => x, _ => 9 }").value == 1
    assert run("switch [1, 2] { [x] => x, _ => 9 }").value == 9


def test_literal_of_other_type_does_not_match():
    assert run('switch "a" { 1 => "int", "a" => "str", _ => "other" }').value == "str"


def test_non_exhaustive():
    diags = knob.Interpreter().check("switch 1 { 1 => 2 }")
    assert [(d.code, d.line, d.col, d.severity) for d in diags] == [("NON_EXHAUSTIVE", 1, 1, "error")]
