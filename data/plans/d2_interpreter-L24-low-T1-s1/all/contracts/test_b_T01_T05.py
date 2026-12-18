"""Boundary tests b_T01_T05: string interpolation."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_basic_and_nested():
    assert cellar.Interpreter().run('const n = 2\n"n=${n + 1}"').value == "n=3"
    assert cellar.Interpreter().run('"${"x${1 + 1}" + "y"}!"').value == "x2y!"


def test_literal_dollar():
    assert cellar.Interpreter().run('"a$b \\$c"').value == "a$b $c"


def test_top_level_form_of_strings():
    assert cellar.Interpreter().run('const s = "q"\n"<${s}>"').value == "<q>"


def test_undefined_inside_uses_original_position():
    diags = cellar.Interpreter().check('const a = 1\nprint(a)\n"xx${nope}"')
    errs = errors(diags)
    assert [d.code for d in errs] == ["UNDEFINED"]
    assert (errs[0].line, errs[0].col) == (3, 6)


def test_unterminated_string_reported_at_quote():
    diags = cellar.Interpreter().check('const a = "abc${1')
    errs = errors(diags)
    assert [d.code for d in errs] == ["SYNTAX"]
    assert (errs[0].line, errs[0].col) == (1, 11)


def test_left_to_right_parts():
    res = cellar.Interpreter().run('"${print(1) == print(2)}"')
    # print returns no value -> NO_VALUE, but output shows left operand first
    assert res.output[:1] == ["1"]
    assert [d.code for d in errors(res.diagnostics)] == ["NO_VALUE"]
