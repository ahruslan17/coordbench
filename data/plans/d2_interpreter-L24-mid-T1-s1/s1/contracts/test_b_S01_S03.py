"""Boundary tests b_S01_S03: string tokens/StrLit <-> interpolation."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_basic_interpolation():
    assert run('const n = 2\n"n=${n + 1}"').value == "n=3"


def test_nested_string_inside_interpolation():
    assert run('"${"x" + "y"}!"').value == "xy!"


def test_bool_uses_top_level_printed_form():
    assert run('"${true}-${"q"}"').value == "true-q"


def test_literal_dollar():
    assert run('"a$b"').value == "a$b"
    assert run('"\\$x"').value == "$x"


def test_unterminated_string_reported_at_opening_quote():
    assert errs(check('"abc ${x')) == [("SYNTAX", 1, 1)]


def test_unterminated_interpolation_reported_at_dollar():
    assert errs(check('"a${b"')) == [("SYNTAX", 1, 3)]


def test_undefined_inside_interpolation_uses_source_position():
    assert errs(check('const s = "v=${zz}"')) == [("UNDEFINED", 1, 16)]


def test_no_value_in_interpolation_after_side_effect():
    res = run('const s = "a${print(1)}"')
    assert res.output == ["1"]
    assert errs(res.diagnostics) == [("NO_VALUE", 1, 15)]


def test_runtime_error_inside_interpolation_keeps_output():
    res = run('const z = 0\nprint("start")\nconst s = "${10 / z}"')
    assert res.output == ["start"]
    assert errs(res.diagnostics) == [("DIV_ZERO", 3, 17)]
