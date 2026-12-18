"""Core behaviour, present in every D2 task.

Tests use canonical keywords (mapped by the ``run``/``check`` fixtures) and compute expected values with
``formulas.Rules``.  Tests that a requirement changes the meaning of carry ``absent(...)``; tests that need
mutable variables declare with ``R.mut`` so they also pass when R17 (``var``/``IMMUTABLE``) is selected.
"""
import pytest

from oracle import R, err, errors, line, ok, pos


# ---------------------------------------------------------------- lexical structure

def test_empty_source_is_a_program(run):
    ok(run(""), value=None, output=[])


def test_line_comments_are_ignored(run):
    ok(run("# first\nlet x = 1  # trailing\nx"), value=1)


def test_underscores_in_int_literals(run):
    ok(run("let a = 1_000_000\nlet b = 1_0\na + b"), value=1_000_010)


def test_double_underscore_is_not_a_literal(run):
    err(run("let x = 1__0"), "SYNTAX")


def test_leading_underscore_is_an_identifier(run):
    src = "_1"
    err(run(src), "UNDEFINED", src, "_1")


def test_statement_separators(run):
    ok(run("let x = 1; let y = 2; x + y"), value=3)
    # a newline ends a statement: `1 2` would be a syntax error, `1\n2` is two statements
    ok(run("1\n2"), value=2)


def test_newlines_inside_brackets_do_not_end_a_statement(run):
    ok(run("let x = (1 +\n         2)\nx"), value=3)
    ok(run("print(1,\n      2)"), output=["1 2"])


@pytest.mark.reqs("R07")
def test_newlines_inside_record_braces_do_not_end_a_statement(run):
    ok(run("let r = {|\n  a: 1,\n  b: 2\n|}\nr.a + r.b"), value=3)
    ok(run("print(1,\n      {|\n        a: 1\n      |}.a)"), output=["1 1"])


def test_newline_before_else_does_not_end_the_if(run):
    ok(run("let x = if false { 1 }\nelse { 2 }\nx"), value=2)
    ok(run("let x = if false { 1 }\nelse if true { 2 }\nelse { 3 }\nx"), value=2)


def test_line_and_column_positions(run):
    src = "let x = 1\n  let y = = 2"
    err(run(src), "SYNTAX", src, "=", 2)


# ---------------------------------------------------------------- grammar

def test_operator_precedence(run):
    ok(run("2 + 3 * 4"), value=14)
    ok(run("(2 + 3) * 4"), value=20)
    ok(run("1 + 2 == 3"), value=True, vtype=bool)


def test_operators_are_left_associative(run):
    ok(run("10 - 3 - 2"), value=5)
    ok(run("100 / 10 / 5"), value=2)
    ok(run("2 * 3 % 4"), value=2)


def test_unary_minus_binds_to_the_postfix_expression(run):
    ok(run("-2 * 3"), value=-6)
    ok(run("- -2"), value=2)
    ok(run("-2 + 3"), value=1)


def test_comparisons_do_not_chain(run):
    src = "let x = 1 < 2 < 3"
    err(run(src), "SYNTAX", src, "<", 1)


def test_comparison_operators_on_ints(run):
    for text, value in [("1 < 2", True), ("2 <= 2", True), ("3 > 2", True), ("3 >= 4", False),
                        ("1 == 1", True), ("1 != 1", False)]:
        ok(run(text), value=value)


# ---------------------------------------------------------------- values and printing

def test_print_forms(run):
    ok(run("print(1, true, -12)"), output=[line(1, True, -12)], value=None)
    ok(run("print()"), output=[""], value=None)


def test_print_lists_arguments_in_order(run):
    ok(run("print(1, 2, 3)"), output=["1 2 3"], value=None)
    ok(run("print(3)\nprint(2)"), output=["3", "2"], value=None)


def test_print_returns_no_value(run):
    res = run("let x = print(7)")
    err(res, "NO_VALUE")
    assert res.output == ["7"]                  # the print happened before the failure


def test_runresult_value_is_the_last_expression_statement(run):
    ok(run("1\n2"), value=2)
    ok(run("let x = 1\nx + 1"), value=2)


def test_runresult_value_is_none_after_a_declaration(run):
    ok(run("let x = 1"), value=None)
    ok(run("print(1)"), value=None, output=["1"])


def test_int_and_bool_python_values(run):
    ok(run("1"), value=1, vtype=int)
    ok(run("true"), value=True, vtype=bool)
    ok(run("false"), value=False, vtype=bool)


# ---------------------------------------------------------------- blocks, scopes, assignment

def test_block_value_is_its_last_expression_statement(run):
    ok(run("{\n  1\n  2\n}"), value=2)
    ok(run("{ let y = 1 }"), value=None)
    res = run("let x = { let y = 1 }")
    err(res, "NO_VALUE")


@pytest.mark.absent("R14")
def test_block_opens_a_new_scope(run):
    src = "let x = 1\n{\n  let x = 2\n  print(x)\n}\nprint(x)"
    ok(run(src), output=["2", "1"], value=None)


def test_inner_declaration_is_not_visible_outside(run):
    src = "{\n  let y = 1\n}\ny"
    err(run(src), "UNDEFINED", src, "y", 1)


def test_assignment_changes_the_nearest_declaration(run):
    src = f"{R.mut} x = 1\n{{\n  x = 2\n}}\nx"
    ok(run(src), value=2)


def test_undefined_names_are_static(run):
    src = "x = 1"
    err(run(src), "UNDEFINED", src, "x")
    src = "y\nlet y = 1"
    err(run(src), "UNDEFINED", src, "y")


def test_redeclaration_in_the_same_scope(run):
    src = "let x = 1\nlet x = 2"
    err(run(src), "REDECLARED", src, "x", 1)
    src = "{\n  let y = 1\n  let y = 2\n}"
    err(run(src), "REDECLARED", src, "y", 1)


# ---------------------------------------------------------------- if as an expression

def test_if_expression_picks_a_branch(run):
    ok(run("if true { 1 } else { 2 }"), value=1)
    ok(run("if false { 1 } else { 2 }"), value=2)


def test_else_if_chain(run):
    src = "if false { 1 } else if true { 2 } else { 3 }"
    ok(run(src), value=2)


def test_if_without_else_has_no_value_when_false(run):
    err(run("let x = if false { 1 }"), "NO_VALUE")
    ok(run("let x = if true { 1 }\nx"), value=1)


def test_if_condition_must_be_bool(run):
    src = "if 1 { 2 }"
    res = run(src)
    err(res, "TYPE_MISMATCH")
    first = errors(res)[0]
    # the failing expression is the condition; when R09 is selected it is the same position (static)
    assert (first.line, first.col) == pos(src, "1")


# ---------------------------------------------------------------- arithmetic, errors, positions

def test_division_and_remainder_follow_the_sampled_rule(run):
    src = "let a = -7\nlet b = 2\na / b"
    ok(run(src), value=R.div(-7, 2))
    ok(run("let a = -7\nlet b = 2\na % b"), value=R.rem(-7, 2))
    ok(run("let a = 7\nlet b = -2\na / b"), value=R.div(7, -2))
    ok(run("let a = 7\nlet b = -2\na % b"), value=R.rem(7, -2))
    ok(run("let a = -7\nlet b = -2\na / b"), value=R.div(-7, -2))
    ok(run("let a = -7\nlet b = -2\na % b"), value=R.rem(-7, -2))


def test_division_by_zero_is_at_the_operator(run):
    src = "let z = 0\n10 / z"
    err(run(src), "DIV_ZERO", src, "/")
    src = "let z = 0\n10 % z"
    err(run(src), "DIV_ZERO", src, "%")


@pytest.mark.absent("R09")
def test_arithmetic_type_mismatch(run):
    err(run("true + 1"), "TYPE_MISMATCH")


@pytest.mark.absent("R09")
def test_equality_of_different_types_is_a_type_mismatch(run):
    err(run("1 == true"), "TYPE_MISMATCH")


def test_static_error_prevents_execution(run):
    res = run("print(1)\nlet x = = 2")
    err(res, "SYNTAX")
    assert res.value is None
    assert res.output == []


def test_runtime_error_keeps_earlier_output(run):
    src = "print(1)\nlet z = 0\n10 / z"
    res = run(src)
    err(res, "DIV_ZERO", src, "/")
    assert res.output == ["1"]
    assert res.value is None


def test_syntax_error_position(run):
    src = "let x = (1 + )"
    err(run(src), "SYNTAX", src, ")")
    src = "let x = 1\nlet y = (2 + )\ny"
    err(run(src), "SYNTAX", src, ")")


@pytest.mark.absent("R26")
def test_check_reports_static_errors_without_running(run, check):
    src = "print(1)\nlet x = = 2"
    res = run(src)
    err(res, "SYNTAX")
    assert res.value is None and res.output == []
    diags = check(src)
    assert [(d.code, d.severity) for d in diags] == [("SYNTAX", "error")]


def test_check_of_a_valid_program_is_empty(check):
    assert [d for d in check("let x = 1\nx + 1") if d.severity == "error"] == []


def test_int_literals_and_their_bounds(run):
    src = "9223372036854775808"
    res = run(src)
    err(res, "OVERFLOW", src, "9223372036854775808")
    assert res.value is None and res.output == []
    ok(run("9223372036854775807"), value=2 ** 63 - 1, vtype=int)


def test_no_value_after_earlier_output(run):
    # the spec does not pin the position of NO_VALUE; the code and the earlier output are what matters
    res = run("print(1)\nlet x = if false { 2 }")
    err(res, "NO_VALUE")
    assert res.output == ["1"]
