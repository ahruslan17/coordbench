"""Boundary tests b_S05_S11: list values <-> list patterns in switch."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_rest_pattern():
    assert run("switch [1, 2, 3] { [a, ...rest] => len(rest), _ => 0 }").value == 2


def test_fixed_list_pattern_needs_exact_length():
    assert run("switch [1, 2, 3] { [a, b] => 1, _ => 2 }").value == 2


def test_empty_list_pattern():
    assert run('switch [] { [] => "e", _ => "n" }').value == "e"


def test_nested_list_pattern_with_literal():
    assert run("switch [1, [2]] { [1, [b]] => b, _ => 0 }").value == 2


def test_no_match_after_warning():
    res = run("switch [1] { [] => 0, [a, b] => 1 }")
    assert [(d.code, d.severity, d.line, d.col) for d in res.diagnostics] == [
        ("NON_EXHAUSTIVE", "warning", 1, 1),
        ("NO_MATCH", "error", 1, 1),
    ]
    assert res.value is None


def test_arms_separated_by_newlines():
    assert run("switch 3 {\n1 => 10\n_ => 20\n}").value == 20


def test_bindings_scoped_to_arm():
    assert errs(check("switch 1 { n => n }\nn")) == [("UNDEFINED", 2, 1)]
