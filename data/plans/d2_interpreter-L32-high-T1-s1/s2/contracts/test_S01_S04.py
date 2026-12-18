"""Boundary tests S01 -> S04 (string interpolation)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def errors(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_interpolated_value():
    assert run('let n = 2\n"n=${n + 1}"').value == "n=3"


def test_nested_interpolation():
    assert run('"a${"b${1 + 1}"}c"').value == "ab2c"


def test_top_level_printed_form_is_inserted():
    assert run('let s = "q"\n"[${s}]"').value == "[q]"
    assert run('"${[1, "a"]}"').value == '[1, "a"]'


def test_literal_dollar():
    assert run('"cost $5 and \\${x}"').value == "cost $5 and ${x}"


def test_positions_inside_interpolation_are_original():
    diags = knob.Interpreter().check('let s = "a${missing}"')
    assert errors(diags) == [("UNDEFINED", 1, 13)]


def test_unterminated_string_with_open_interpolation_reports_quote():
    diags = knob.Interpreter().check('let s = "ab ${1 + ')
    assert errors(diags) == [("SYNTAX", 1, 9)]


def test_no_value_inside_interpolation():
    res = run('print("x")\n"${print(1)}"')
    assert res.output == ["x", "1"]
    assert errors(res.diagnostics) == [("NO_VALUE", 2, 4)]
