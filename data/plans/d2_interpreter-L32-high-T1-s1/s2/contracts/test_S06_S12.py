"""Boundary tests S06 -> S12 (for over lists and strings)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def errors(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_for_over_list():
    assert run("var t = 0\nfor x in [1, 2, 3] { t = t + x }\nt").value == 6


def test_for_over_string():
    assert run('var s = ""\nfor c in "abc" { s = c + s }\ns').value == "cba"


def test_for_over_int_is_type_mismatch():
    assert errors(run("for x in 5 { }")) == [("TYPE_MISMATCH", 1, 10)]


def test_loop_has_no_value():
    res = run("var i = 0\nwhile i < 2 { i = i + 1 }")
    assert errors(res) == []
    assert res.value is None


def test_infinite_loop_hits_step_limit():
    res = run("while true { }")
    assert [d.code for d in res.diagnostics if d.severity == "error"] == ["STEP_LIMIT"]
