"""Boundary tests S05 (lists) -> S11 (loops)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_for_over_list_elements():
    res = run("var t = 0\nfor x in [1, 2, 3] { t = t + x }\nt")
    assert errors(res.diagnostics) == []
    assert res.value == 6


def test_for_over_string_characters():
    res = run('var s = ""\nfor c in "abc" { s = c + s }\ns')
    assert res.value == "cba"


def test_for_prints_in_order_and_has_no_value():
    res = run("for x in [1, 2] { print(x) }")
    assert errors(res.diagnostics) == []
    assert res.output == ["1", "2"]
    assert res.value is None


def test_for_over_int_is_type_mismatch():
    res = run("var v = 5\nfor x in v { print(x) }")
    assert [d.code for d in errors(res.diagnostics)] == ["TYPE_MISMATCH"]


def test_iterating_does_not_change_the_list():
    res = run("let xs = [1, 2]\nvar n = 0\nfor x in xs { n = n + x }\nxs")
    assert res.value == [1, 2]


def test_loop_variable_is_immutable():
    diags = tally.Interpreter().check("for x in [1] { x = 2 }")
    assert [d.code for d in errors(diags)] == ["IMMUTABLE"]
