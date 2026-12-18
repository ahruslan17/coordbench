"""R11-R22: loops, pattern matching, functions, closures, lambdas/HOFs, exceptions, immutability,
string functions, math, dates, number formatting and sorting, plus one test per coupling edge that
involves R11-R22.

Expected values come from ``formulas.Rules`` (sampled rules such as the remainder sign, the rounding
rule, the thousands separator, the match severity and the shadowing rule) or from literal facts of the
spec text.  Tests that need another requirement carry it in ``reqs(...)`` too.
"""
from datetime import date
from decimal import Decimal

import pytest

from oracle import R, dec, err, errors, ok, pos, warnings


# ---------------------------------------------------------------- R11 loops

@pytest.mark.reqs("R11")
def test_r11_while_counts_and_prints(run):
    src = f"""{R.mut} i = 0
while i < 3 {{
  print(i)
  i = i + 1
}}"""
    ok(run(src), output=["0", "1", "2"], value=None)
    ok(run(f"{R.mut} i = 0\nwhile i < 3 {{ i = i + 1 }}\ni"), value=3)


@pytest.mark.reqs("R11")
def test_r11_break_and_continue_affect_the_innermost_loop(run):
    src = f"""{R.mut} i = 0
{R.mut} total = 0
while i < 3 {{
  i = i + 1
  {R.mut} j = 0
  while j < 3 {{
    j = j + 1
    if j == 2 {{ continue }}
    if j == 3 {{ break }}
    total = total + 1
  }}
}}
total"""
    # only `j == 1` reaches `total = total + 1`, once per outer iteration
    ok(run(src), value=3)


@pytest.mark.reqs("R11")
def test_r11_break_and_continue_outside_a_loop_are_syntax(run):
    src = "1\nbreak"
    err(run(src), "SYNTAX", src, "break")
    src = "1\ncontinue"
    err(run(src), "SYNTAX", src, "continue")


@pytest.mark.reqs("R11")
def test_r11_a_loop_is_a_statement_with_no_value(run):
    ok(run("while false { 1 }"), value=None)
    res = run("let x = {\n  while false { 1 }\n}")
    err(res, "NO_VALUE")
    assert res.value is None


@pytest.mark.reqs("R11")
def test_r11_while_condition_must_be_bool(run):
    err(run("while 1 { }"), "TYPE_MISMATCH")


@pytest.mark.reqs("R06", "R11")
def test_r11_for_iterates_list_elements(run):
    src = f"""{R.mut} total = 0
for x in [1, 2, 3] {{ total = total + x }}
total"""
    ok(run(src), value=6)
    ok(run("for x in [] { print(x) }"), value=None)


@pytest.mark.reqs("R01", "R11")
def test_r11_for_iterates_string_characters(run):
    src = f"""{R.mut} out = ""
for c in "abc" {{ out = out + c }}
out"""
    ok(run(src), value="abc")
    ok(run(f"{R.mut} n = 0\nfor c in \"héllo\" {{ n = n + 1 }}\nn"), value=5)


@pytest.mark.reqs("R11")
def test_r11_for_requires_a_list_or_string(run):
    err(run("for x in 1 { }"), "TYPE_MISMATCH")


# ---------------------------------------------------------------- R12 pattern matching

@pytest.mark.reqs("R12")
def test_r12_literal_patterns_first_match_wins(run):
    ok(run("match 2 { 1 => 10, 2 => 20, _ => 30 }"), value=20)
    # a wildcard written first wins over a later literal arm; the final arm is a catch-all
    ok(run("match 1 { _ => 10, 1 => 20, _ => 30 }"), value=10)


@pytest.mark.reqs("R12")
def test_r12_wildcard_and_binding_patterns(run):
    ok(run("match 9 { 1 => 10, _ => 20 }"), value=20)
    ok(run("match 5 { n => n + 1 }"), value=6)
    # both `true` and `false` literal arms are exhaustive: no NON_EXHAUSTIVE
    res = run("match true { true => 1, false => 2 }")
    ok(res, value=1)
    assert not [d for d in res.diagnostics if d.code == "NON_EXHAUSTIVE"]


@pytest.mark.reqs("R12")
def test_r12_no_match_is_at_the_match_keyword(run):
    src = "match 3 { 1 => 10, 2 => 20 }"
    res = run(src)
    if R.match_severity == "error":
        # the static NON_EXHAUSTIVE prevents the run, so NO_MATCH is never reached
        err(res, "NON_EXHAUSTIVE", src, "match")
        assert res.value is None
    else:
        err(res, "NO_MATCH", src, "match")


@pytest.mark.reqs("R12")
def test_r12_non_exhaustive_uses_the_sampled_severity(run):
    src = "match 1 { 1 => 10 }"
    res = run(src)
    diags = [d for d in res.diagnostics if d.code == "NON_EXHAUSTIVE"]
    assert len(diags) == 1, [d.code for d in res.diagnostics]
    assert diags[0].severity == R.match_severity
    assert (diags[0].line, diags[0].col) == pos(src, "match")
    if R.match_severity == "error":
        assert res.value is None and res.output == []
        assert [d.code for d in errors(res)] == ["NON_EXHAUSTIVE"]
    else:
        # a warning does not prevent the run: the matching arm is evaluated normally
        assert res.value == 10, res.value
        assert not errors(res)


@pytest.mark.reqs("R12")
def test_r12_non_exhaustive_requires_a_catch_all_last_arm(run):
    # a catch-all in the middle does not make the match exhaustive
    src = "match 1 { _ => 10, 1 => 20 }"
    res = run(src)
    diags = [d for d in res.diagnostics if d.code == "NON_EXHAUSTIVE"]
    assert len(diags) == 1, [d.code for d in res.diagnostics]
    assert diags[0].severity == R.match_severity
    assert (diags[0].line, diags[0].col) == pos(src, "match")
    if R.match_severity == "error":
        assert res.value is None
    else:
        # the first (wildcard) arm wins when the run is allowed to continue
        ok(res, value=10)
    # a bare identifier as the LAST arm is a catch-all
    res = run("match 1 { 1 => 10, n => n }")
    assert not [d for d in res.diagnostics if d.code == "NON_EXHAUSTIVE"]
    ok(res, value=10)
    # both `true` and `false` literal arms are exhaustive even when `false` is not last
    res = run("match true { false => 1, true => 2 }")
    assert not [d for d in res.diagnostics if d.code == "NON_EXHAUSTIVE"]
    ok(res, value=2)


@pytest.mark.reqs("R12")
def test_r12_bindings_are_scoped_to_their_arm(run):
    src = "match 1 {\n  n => n\n}\nn"
    err(run(src), "UNDEFINED", src, "n", 2)


@pytest.mark.reqs("R12")
def test_r12_the_value_is_the_arms_value(run):
    ok(run("match 2 { 1 => 10, _ => 20 }"), value=20)
    ok(run("match 2 { 1 => { 10 }, _ => { 20 } }"), value=20)


@pytest.mark.reqs("R12")
def test_r12_arms_may_be_separated_by_newlines(run):
    src = "match 2 {\n  1 => 10\n  2 => 20\n  _ => 30\n}"
    ok(run(src), value=20)



# ---------------------------------------------------------------- R13 functions

@pytest.mark.reqs("R13")
def test_r13_declaration_body_value_and_call(run):
    ok(run("fn f(a) { a + 1 }\nf(2)"), value=3)
    ok(run("fn f(a) { print(a) }\nf(4)"), output=["4"], value=None)


@pytest.mark.reqs("R13")
def test_r13_named_arguments_after_positional(run):
    ok(run("fn f(a, b) { a - b }\nf(5, b = 1)"), value=4)
    ok(run("fn f(a, b) { a * b }\nf(4, b = 3)"), value=12)


@pytest.mark.reqs("R13")
def test_r13_defaults_are_evaluated_per_call_after_explicit_args(run):
    ok(run("fn f(a, b = a * 2) { b }\nf(3)"), value=6)
    ok(run("fn g(a, b = a + 1) { b }\ng(1) + g(10)"), value=13)
    ok(run("fn h(a = 1, b = 2) { a + b }\nh()"), value=3)
    # a default may refer to earlier parameters, including earlier defaulted ones
    ok(run("fn f(a = 1, b = a + 1, c = b * 2) { c }\nf(3)"), value=8)
    # explicit arguments are bound before the remaining defaults are evaluated
    ok(run("fn f(a = 1, b = a + 1, c = b * 2) { c }\nf(3, b = 10)"), value=20)
    # the default expression is evaluated at each call, not once at declaration
    src = f"""{R.mut} n = 0
fn f(a = n) {{ a }}
n = 1
{R.mut} x = f()
n = 2
{R.mut} y = f()
x + y"""
    ok(run(src), value=3)


@pytest.mark.reqs("R13")
def test_r13_arity_errors_are_at_the_calls_parenthesis(run):
    src = "fn f(a) { a }\nf()"
    err(run(src), "ARITY", src, "(", 1)
    src = "fn f(a) { a }\nf(1, b = 2)"
    err(run(src), "ARITY", src, "(", 1)
    src = "fn f(a) { a }\nf(1, a = 2)"
    err(run(src), "ARITY", src, "(", 1)


@pytest.mark.reqs("R13")
def test_r13_early_and_bare_return(run):
    src = "fn f(n) {\n  if n > 0 { return 1 }\n  2\n}\nf(1)"
    ok(run(src), value=1)
    ok(run("fn f(n) {\n  if n > 0 { return 1 }\n  2\n}\nf(-1)"), value=2)
    res = run("fn g() { return }\nlet x = g()")
    err(res, "NO_VALUE")


@pytest.mark.reqs("R13")
def test_r13_return_outside_a_function_is_syntax(run):
    src = "return 1"
    err(run(src), "SYNTAX", src, "return")


@pytest.mark.reqs("R13")
def test_r13_recursion_sees_its_own_name(run):
    src = """fn fact(n) {
  if n <= 1 { 1 } else { n * fact(n - 1) }
}
fact(5)"""
    ok(run(src), value=120)


@pytest.mark.reqs("R13")
def test_r13_printed_form_and_value_of_a_function(run):
    ok(run("fn f(a) { a }\nprint(f)"), output=["<fn f>"])
    ok(run("fn f(a) { a }\nlet g = f\ng(3)"), value=3)


# ---------------------------------------------------------------- R14 closures

@pytest.mark.reqs("R13", "R14")
def test_r14_capture_by_reference_sees_later_assignments(run):
    src = f"""{R.mut} n = 1
fn f() {{ n }}
n = 2
f()"""
    ok(run(src), value=2)


@pytest.mark.reqs("R13", "R14")
def test_r14_assignment_inside_a_function_changes_the_captured_variable(run):
    src = f"""{R.mut} n = 0
fn inc() {{ n = n + 1 }}
inc()
inc()
n"""
    ok(run(src), value=2)


@pytest.mark.reqs("R13", "R14")
def test_r14_shadowing_follows_the_sampled_rule(run):
    src = "let x = 1\nfn f() {\n  let x = 2\n  x\n}\nf()"
    res = run(src)
    if R.shadowing_error:
        err(res, "SHADOWED", src, "x", 1)
        assert res.value is None
    else:
        ok(res, value=2)
    # a parameter that shadows an enclosing name is included in the rule
    src = "let y = 1\nfn g(y) { y }\ng(2)"
    res = run(src)
    if R.shadowing_error:
        err(res, "SHADOWED", src, "y", 1)
    else:
        ok(res, value=2)


@pytest.mark.reqs("R13", "R14")
def test_r14_returned_closures_keep_their_captured_scope(run):
    src = """fn make(n) {
  fn get() { n }
  get
}
let g = make(7)
g()"""
    ok(run(src), value=7)
    ok(run("fn make(n) {\n  fn get() { n + 1 }\n  get\n}\nlet a = make(1)\nlet b = make(10)\na() + b()"), value=13)


# ---------------------------------------------------------------- R15 lambdas and HOFs

@pytest.mark.reqs("R06", "R15")
def test_r15_lambdas_are_values_with_printed_form_fn(run):
    ok(run("let f = |x| x + 1\nf(2)"), value=3)
    ok(run("print(|x| x)"), output=["<fn>"])
    ok(run("let f = |x, y| x * y\nf(3, 4)"), value=12)


@pytest.mark.reqs("R06", "R15")
def test_r15_map(run):
    ok(run("map([1, 2, 3], |x| x * 2)"), value=[2, 4, 6])
    ok(run("map([], |x| x)"), value=[])


@pytest.mark.reqs("R06", "R15")
def test_r15_filter(run):
    ok(run("filter([1, 2, 3, 4], |x| x % 2 == 0)"), value=[2, 4])
    ok(run("filter([1, 2], |x| false)"), value=[])


@pytest.mark.reqs("R06", "R15")
def test_r15_reduce_is_a_left_fold(run):
    ok(run("reduce([1, 2, 3], |acc, x| acc - x, 10)"), value=4)
    ok(run("reduce([1, 2, 3], |acc, x| acc * x, 1)"), value=6)
    ok(run("reduce([], |acc, x| acc + x, 7)"), value=7)


@pytest.mark.reqs("R06", "R13", "R15")
def test_r15_functions_can_be_stored_and_passed(run):
    ok(run("let fs = [|x| x + 1, |x| x * 2]\nfs[1](3)"), value=6)
    ok(run("fn apply(f, v) { f(v) }\napply(|x| x - 1, 5)"), value=4)


# ---------------------------------------------------------------- R16 exceptions

@pytest.mark.reqs("R01", "R16")
def test_r16_raise_and_catch_a_user_code(run):
    src = f"""{R.mut} code = "none"
try {{ raise "MY_ERR" }} catch e {{ code = e.code }}
code"""
    ok(run(src), value="MY_ERR")


@pytest.mark.reqs("R01", "R16")
def test_r16_caught_record_fields_and_their_positions(run):
    src = f"""let z = 0
{R.mut} code = "none"
try {{ 10 / z }} catch e {{ code = e.code }}
code"""
    ok(run(src), value="DIV_ZERO")
    src = f"""let z = 0
{R.mut} line = 0
try {{ 10 / z }} catch e {{ line = e.line }}
line"""
    ok(run(src), value=pos(src, "/")[0], vtype=int)
    src = f"""let z = 0
{R.mut} col = 0
try {{ 10 / z }} catch e {{ col = e.col }}
col"""
    ok(run(src), value=pos(src, "/")[1], vtype=int)


@pytest.mark.reqs("R01", "R16")
def test_r16_try_without_an_error_keeps_the_first_block_value(run):
    src = f"""{R.mut} n = 0
try {{ n = 1 }} catch e {{ n = 2 }}
n"""
    ok(run(src), value=1)
    res = run(f"{R.mut} n = 0\ntry {{ print(1) }} catch e {{ print(2) }}")
    ok(res, output=["1"], value=None)
    # try/catch is an expression: its value is the value of the block that ran last
    ok(run("let x = try { 1 } catch e { 2 }\nx"), value=1)
    ok(run('let x = try { raise "E" } catch e { 2 }\nx'), value=2)
    # a non-constant failure, so the test is unaffected by constant folding (R29)
    ok(run('let z = 0\nlet x = try { 10 / z } catch e { e.code }\nx'), value="DIV_ZERO")
    ok(run(f"""let x = try {{ 1 }} catch e {{ 2 }}
let y = try {{ raise "E" }} catch e {{ x + 1 }}
y"""), value=2)


@pytest.mark.reqs("R01", "R16")
def test_r16_raise_requires_a_valid_code_string(run):
    err(run("raise 1"), "TYPE_MISMATCH")
    err(run('raise "bad code"'), "TYPE_MISMATCH")
    err(run('raise "lower"'), "TYPE_MISMATCH")


@pytest.mark.reqs("R01", "R16")
def test_r16_uncaught_user_error_ends_the_run_with_its_code(run):
    res = run('print(1)\nraise "MY_ERR"')
    err(res, "MY_ERR")
    assert res.value is None and res.output == ["1"]


@pytest.mark.reqs("R01", "R15", "R16")
def test_r16_lambda_stack_frames_use_the_fn_name(run):
    src = "let f = |x| 10 / x\nf(0)"
    d = err(run(src), "DIV_ZERO", src, "/")
    line, col = pos(src, "/")
    call_line, call_col = pos(src, "f(0)")
    expected = f"<fn>@{line}:{col} <- main@{call_line}:{call_col + 1}"
    assert d.message.strip() == expected, d.message


@pytest.mark.reqs("R01", "R16")
def test_r16_rethrow_from_a_catch_block(run):
    src = f"""{R.mut} code = "none"
try {{
  try {{ raise "A" }} catch e {{ raise "B" }}
}} catch e2 {{ code = e2.code }}
code"""
    ok(run(src), value="B")



@pytest.mark.reqs("R01", "R13", "R16")
@pytest.mark.inv("G5")
def test_r16_limit_codes_are_not_catchable(run):
    src = """fn f(n) {
  f(n + 1)
}
try {
  f(0)
} catch e {
  "caught"
}"""
    err(run(src), "DEPTH_LIMIT")


# ---------------------------------------------------------------- R17 immutability

@pytest.mark.reqs("R17")
def test_r17_assigning_to_a_let_is_immutable_at_the_target(run):
    src = "let x = 1\nx = 2"
    err(run(src), "IMMUTABLE", src, "x", 1)


@pytest.mark.reqs("R17")
def test_r17_var_is_assignable(run):
    ok(run("var x = 1\nx = 2\nx"), value=2)
    ok(run("var x = 1\n{\n  x = 2\n}\nx"), value=2)


@pytest.mark.reqs("R17")
def test_r17_immutable_is_static_and_prevents_the_run(run):
    src = "print(1)\nlet x = 1\nx = 2"
    res = run(src)
    err(res, "IMMUTABLE", src, "x", 1)
    assert res.output == [] and res.value is None


@pytest.mark.reqs("R17")
def test_r17_a_let_is_readable_and_immutable_in_nested_blocks(run):
    ok(run("let x = 1\nlet y = {\n  x\n}\ny"), value=1)
    src = "let x = 1\n{\n  x = 2\n}"
    err(run(src), "IMMUTABLE", src, "x", 1)


@pytest.mark.reqs("R09", "R17")
def test_r17_annotations_are_allowed_on_var(run):
    ok(run("var x: Int = 1\nx = 2\nx"), value=2, vtype=int)


@pytest.mark.reqs("R13", "R17")
def test_r17_assignment_to_a_captured_let_is_immutable(run):
    src = "let x = 1\nfn f() {\n  x = 2\n}\nf()"
    err(run(src), "IMMUTABLE", src, "x", 1)


# ---------------------------------------------------------------- R18 string functions

@pytest.mark.reqs("R01", "R18")
def test_r18_upper_and_lower_are_unicode_aware(run):
    ok(run('upper("héllo")'), value="HÉLLO")
    ok(run('lower("ÄÖÜ")'), value="äöü")
    ok(run('upper("straße")'), value="STRASSE")


@pytest.mark.reqs("R01", "R18")
def test_r18_trim_removes_spaces_tabs_and_newlines(run):
    ok(run('trim(" \\t\\n hi there \\n\\t ")'), value="hi there")
    ok(run('trim("")'), value="")


@pytest.mark.reqs("R01", "R18")
def test_r18_split_and_empty_separator(run):
    ok(run('split("a,b,c", ",")'), value=["a", "b", "c"])
    ok(run('split("abc", "b")'), value=["a", "c"])
    ok(run('split("", ",")'), value=[""])
    # empty fields are kept
    ok(run('split("a,,b", ",")'), value=["a", "", "b"])
    ok(run('split(",a", ",")'), value=["", "a"])
    ok(run('split("a,", ",")'), value=["a", ""])
    ok(run('split("a,,,b", ",")'), value=["a", "", "", "b"])
    err(run('split("abc", "")'), "ARG")


@pytest.mark.reqs("R01", "R18")
def test_r18_join(run):
    ok(run('join(["a", "b"], "-")'), value="a-b")
    ok(run('join([], "-")'), value="")
    ok(run('join(["x"], ",")'), value="x")


@pytest.mark.reqs("R01", "R18")
def test_r18_replace_all_non_overlapping_occurrences(run):
    ok(run('replace("aaaa", "aa", "b")'), value="bb")
    ok(run('replace("abc", "b", "")'), value="ac")
    ok(run('replace("abc", "x", "y")'), value="abc")
    err(run('replace("abc", "", "x")'), "ARG")


@pytest.mark.reqs("R01", "R18")
def test_r18_wrong_argument_types_are_type_mismatch(run):
    err(run("upper(1)"), "TYPE_MISMATCH")
    err(run('split("a", 1)'), "TYPE_MISMATCH")
    err(run('join("ab", ",")'), "TYPE_MISMATCH")
    err(run('replace("abc", 1, "x")'), "TYPE_MISMATCH")


# ---------------------------------------------------------------- R19 math

@pytest.mark.reqs("R02", "R19")
def test_r19_min_max_abs_on_int(run):
    ok(run("min(3, 5)"), value=3, vtype=int)
    ok(run("max(-1, -2)"), value=-1, vtype=int)
    ok(run("abs(-7)"), value=7, vtype=int)
    ok(run("abs(7)"), value=7, vtype=int)


@pytest.mark.reqs("R02", "R19")
def test_r19_pow_and_its_argument_rule(run):
    ok(run("pow(2, 10)"), value=1024, vtype=int)
    ok(run("pow(2, 0)"), value=1, vtype=int)
    src = "pow(2, -1)"
    err(run(src), "ARG", src, "pow")


@pytest.mark.reqs("R02", "R19")
@pytest.mark.inv("G3")
def test_r19_pow_and_abs_overflow(run):
    # runtime errors of these functions are reported at the function name
    src = "pow(2, 63)"
    err(run(src), "OVERFLOW", src, "pow")
    src = "let m = -9223372036854775807 - 1\nabs(m)"
    err(run(src), "OVERFLOW", src, "abs")


@pytest.mark.reqs("R02", "R19")
def test_r19_round_uses_the_sampled_rule_on_ties(run):
    for text, places in (("2.5", 0), ("-2.5", 0), ("2.665", 2), ("-2.665", 2)):
        want = R.rounded(dec(text), places)
        res = ok(run(f"round({text}, {places})"), value=want, vtype=Decimal)
        # the result is a Dec with exactly `places` decimal places, even for trailing zeros
        assert res.value.as_tuple().exponent == -places, res.value
        ok(run(f"print(round({text}, {places}))"), output=[R.show(want)])


@pytest.mark.reqs("R02", "R19")
def test_r19_round_places_must_be_non_negative(run):
    res = ok(run("round(1.234, 2)"), value=R.rounded(dec("1.234"), 2), vtype=Decimal)
    assert res.value.as_tuple().exponent == -2
    res = ok(run("round(2.0, 3)"), value=R.rounded(dec("2.0"), 3), vtype=Decimal)
    assert res.value.as_tuple().exponent == -3
    ok(run("print(round(2.0, 3))"), output=["2.000"])
    res = ok(run("round(1.6, 0)"), value=R.rounded(dec("1.6"), 0), vtype=Decimal)
    assert res.value.as_tuple().exponent == 0
    src = "round(1.2, -1)"
    err(run(src), "ARG", src, "round")


@pytest.mark.reqs("R02", "R19")
def test_r19_min_max_abs_on_dec(run):
    ok(run("min(1.5, 2.5)"), value=dec("1.5"), vtype=Decimal)
    ok(run("max(1.5, 2.5)"), value=dec("2.5"), vtype=Decimal)
    ok(run("abs(-2.50)"), value=Decimal("2.50"), vtype=Decimal)


@pytest.mark.reqs("R02", "R19")
def test_r19_wrong_argument_types_are_type_mismatch(run):
    src = "min(true, false)"
    err(run(src), "TYPE_MISMATCH", src, "min")
    src = "pow(true, 2)"
    err(run(src), "TYPE_MISMATCH", src, "pow")


# ---------------------------------------------------------------- R20 dates

@pytest.mark.reqs("R20")
def test_r20_literal_value_and_printed_form(run):
    ok(run("@2024-03-01"), value=date(2024, 3, 1), vtype=date)
    ok(run("print(@2024-03-01)"), output=["2024-03-01"])


@pytest.mark.reqs("R20")
def test_r20_invalid_dates_are_syntax_at_the_literal(run):
    for text in ("@2024-02-30", "@2024-13-01", "@2024-00-10", "@2024-04-31"):
        src = f"let d = {text}"
        err(run(src), "SYNTAX", src, text)


@pytest.mark.reqs("R20")
def test_r20_add_days(run):
    ok(run("add_days(@2024-02-28, 2)"), value=date(2024, 3, 1), vtype=date)
    ok(run("add_days(@2024-03-01, -1)"), value=date(2024, 2, 29), vtype=date)
    ok(run("add_days(@2023-12-31, 1)"), value=date(2024, 1, 1), vtype=date)


@pytest.mark.reqs("R20")
def test_r20_diff_days_is_a_minus_b(run):
    ok(run("diff_days(@2024-03-01, @2024-02-28)"), value=2, vtype=int)
    ok(run("diff_days(@2024-02-28, @2024-03-01)"), value=-2, vtype=int)
    ok(run("diff_days(@2024-01-01, @2024-01-01)"), value=0, vtype=int)


@pytest.mark.reqs("R20")
def test_r20_weekday_is_iso(run):
    ok(run("weekday(@2024-03-04)"), value=1)  # Monday
    ok(run("weekday(@2024-03-01)"), value=5)  # Friday
    ok(run("weekday(@2024-03-03)"), value=7)  # Sunday


@pytest.mark.reqs("R20")
def test_r20_comparisons(run):
    ok(run("@2024-01-01 < @2024-01-02"), value=True)
    ok(run("@2024-01-02 <= @2024-01-02"), value=True)
    ok(run("@2024-01-01 == @2024-01-01"), value=True)
    ok(run("@2024-01-01 != @2024-01-02"), value=True)
    ok(run("@2024-01-02 > @2024-01-01"), value=True)


@pytest.mark.reqs("R20")
def test_r20_leap_years(run):
    ok(run("@2024-02-29"), value=date(2024, 2, 29), vtype=date)
    src = "let d = @2023-02-29"
    err(run(src), "SYNTAX", src, "@2023-02-29")


# ---------------------------------------------------------------- R21 number formatting

@pytest.mark.reqs("R01", "R21")
def test_r21_thousands_separator_and_places(run):
    ok(run("fmt(1234567, 2)"), value=R.fmt(1234567, 2))
    ok(run("fmt(1234567, 0)"), value=R.fmt(1234567, 0))
    ok(run("fmt(999, 2)"), value=R.fmt(999, 2))


@pytest.mark.reqs("R01", "R21")
def test_r21_rounding_uses_the_sampled_rule(run):
    for text, places in (("2.665", 2), ("1.005", 2), ("2.5", 0)):
        want = R.fmt(dec(text), places)
        ok(run(f"fmt({text}, {places})"), value=want)


@pytest.mark.reqs("R01", "R21")
def test_r21_negative_numbers_get_a_leading_minus(run):
    ok(run("fmt(-1234.5, 1)"), value=R.fmt(dec("-1234.5"), 1))
    ok(run("fmt(-1, 2)"), value=R.fmt(-1, 2))
    assert R.fmt(-1, 2).startswith("-")


@pytest.mark.reqs("R01", "R21")
def test_r21_zero_places_and_int_inputs(run):
    ok(run("fmt(0, 0)"), value=R.fmt(0, 0))
    ok(run("fmt(42, 3)"), value=R.fmt(42, 3))
    ok(run("fmt(1234, 0)"), value=R.fmt(1234, 0))


@pytest.mark.reqs("R01", "R21")
def test_r21_formatting_keeps_the_exact_number_of_places(run):
    text = R.fmt(dec("1.2"), 3)
    ok(run("fmt(1.2, 3)"), value=text)
    assert text.endswith(".200")


# ---------------------------------------------------------------- R22 sorting

@pytest.mark.reqs("R06", "R22")
def test_r22_sort_numbers_ascending_and_returns_a_new_list(run):
    ok(run("sort([3, 1, 2])"), value=[1, 2, 3], vtype=list)


@pytest.mark.reqs("R06", "R22")
def test_r22_sort_does_not_change_the_input_list(run):
    src = "let xs = [3, 1, 2]\nlet ys = sort(xs)\nprint(ys)\nprint(xs)"
    ok(run(src), output=["[1, 2, 3]", "[3, 1, 2]"])


@pytest.mark.reqs("R06", "R22")
def test_r22_sort_negative_numbers_and_duplicates(run):
    ok(run("sort([0, -1, 5, -10])"), value=[-10, -1, 0, 5])
    ok(run("sort([2, 1, 2, 1])"), value=[1, 1, 2, 2])


@pytest.mark.reqs("R06", "R22")
def test_r22_empty_and_single_element_lists(run):
    ok(run("sort([])"), value=[])
    ok(run("sort([7])"), value=[7])


@pytest.mark.reqs("R01", "R06", "R15", "R22")
def test_r22_sort_is_stable_with_a_key(run):
    ok(run("sort([3, 1, 2, 4], |x| x % 2)"), value=[2, 4, 3, 1])
    ok(run('sort(["aa", "b", "cc"], |s| len(s))'), value=["b", "aa", "cc"])


@pytest.mark.reqs("R01", "R06", "R22")
def test_r22_sort_strings_by_code_points_and_mixed_is_an_error(run):
    ok(run('sort(["b", "a", "B"])'), value=["B", "a", "b"])
    ok(run('sort(["a", "A"])'), value=["A", "a"])
    # any mix other than Int/Dec is a TYPE_MISMATCH at the name `sort`
    src = 'sort([1, "a"])'
    err(run(src), "TYPE_MISMATCH", src, "sort")
    src = "sort([true, false])"
    err(run(src), "TYPE_MISMATCH", src, "sort")


@pytest.mark.reqs("R06", "R20", "R22")
def test_r22_sort_dates(run):
    src = "sort([@2024-03-01, @2023-12-31, @2024-01-01])"
    ok(run(src), value=[date(2023, 12, 31), date(2024, 1, 1), date(2024, 3, 1)])
    src = "sort([@2024-01-01, 1])"
    err(run(src), "TYPE_MISMATCH", src, "sort")


@pytest.mark.reqs("R02", "R06", "R22")
def test_r22_sort_decimals(run):
    ok(run("sort([2.5, 2.25, 3.0])"), value=[dec("2.25"), dec("2.5"), dec("3.0")])
    # Int and Dec elements compare numerically with each other
    ok(run("sort([2, 1.5, 3])"), value=[dec("1.5"), 2, 3])


# ---------------------------------------------------------------- edges involving R11-R22

@pytest.mark.reqs("R01", "R18")
def test_edge_r01_r18_string_functions_work_on_code_points(run):
    ok(run('upper("héllo")'), value="HÉLLO")
    ok(run('len(upper("héllo"))'), value=5)
    ok(run('split("aé", "é")'), value=["a", ""])


@pytest.mark.reqs("R09", "R13")
def test_edge_r09_r13_static_mismatch_inside_a_function(run):
    src = "fn f() { 1 + true }\nf()"
    err(run(src), "TYPE_MISMATCH", src, "+")


@pytest.mark.reqs("R09", "R15")
def test_edge_r09_r15_static_mismatch_inside_a_lambda(run):
    src = "let f = |x| 1 + true\nf(0)"
    err(run(src), "TYPE_MISMATCH", src, "+")


@pytest.mark.reqs("R09", "R20")
def test_edge_r09_r20_date_annotations(run):
    ok(run("let d: Date = @2024-01-01\nd"), value=date(2024, 1, 1))
    src = "let d: Date = 1"
    err(run(src), "TYPE_MISMATCH", src, "1")


@pytest.mark.reqs("R09", "R12")
def test_edge_r09_r12_static_mismatch_inside_a_match_arm(run):
    src = "match 1 { _ => 1 + true }"
    err(run(src), "TYPE_MISMATCH", src, "+")


@pytest.mark.reqs("R12", "R06")
def test_edge_r12_r06_list_patterns(run):
    ok(run('match [1, 2] { [a, b] => a + b, _ => 0 }'), value=3)
    ok(run('match [1, 2, 3] { [a, ...rest] => len(rest), _ => 0 }'), value=2)
    ok(run('match [1] { [a, b] => a + b, _ => 0 }'), value=0)


@pytest.mark.reqs("R12", "R07")
def test_edge_r12_r07_record_patterns(run):
    ok(run('match {| a: 1, b: 2 |} { {| a: 1, b |} => b, _ => 0 }'), value=2)
    # a record pattern only lists the fields it needs; extra fields are allowed
    ok(run('match {| a: 1, b: 2, c: 3 |} { {| a |} => a, _ => 0 }'), value=1)
    ok(run('match {| a: 1, b: 2, c: 3 |} { {| b, c |} => b + c, _ => 0 }'), value=5)
    ok(run('match {| a: 1 |} { {| a: 2, b |} => b, _ => 0 }'), value=0)


@pytest.mark.reqs("R12", "R08")
def test_edge_r12_r08_nil_pattern(run):
    ok(run("match nil { nil => 10, _ => 20 }"), value=10)
    ok(run("match 1 { nil => 10, _ => 20 }"), value=20)


@pytest.mark.reqs("R06", "R11", "R14", "R15")
def test_edge_r14_r11_the_for_variable_is_fresh_per_iteration(run):
    src = f"""{R.mut} fs = []
for i in [1, 2, 3] {{
  fs = push(fs, |x| i)
}}
fs[0](0) + fs[1](0) + fs[2](0)"""
    # one shared variable would make every closure return 3 (sum 9)
    ok(run(src), value=6)


@pytest.mark.reqs("R13", "R14", "R17")
def test_edge_r14_r17_assignment_through_a_closure_to_a_var(run):
    src = """var n = 0
fn inc() { n = n + 1 }
inc()
inc()
n"""
    ok(run(src), value=2)


@pytest.mark.reqs("R13", "R14")
def test_edge_r13_r14_a_function_sees_later_assignments(run):
    src = f"""{R.mut} n = 1
fn f() {{ n }}
n = 2
f()"""
    ok(run(src), value=2)


@pytest.mark.reqs("R14", "R15")
def test_edge_r15_r14_a_lambda_captures_by_reference(run):
    src = f"""{R.mut} n = 1
let f = |x| n + x
n = 10
f(5)"""
    ok(run(src), value=15)


@pytest.mark.reqs("R01", "R16", "R23")
def test_edge_r16_r23_an_error_in_an_imported_module_is_caught(pkg):
    files = {"m": R.mapped('raise "BOOM"')}
    src = R.mapped(f"""{R.mut} code = "none"
try {{ import "m" }} catch e {{ code = e.code }}
code""")
    res = pkg.Interpreter(files=files).run(src)
    ok(res, value="BOOM")


@pytest.mark.reqs("R01", "R13", "R16", "R28")
def test_edge_r16_r28_trace_records_the_call_that_raised(run):
    src = 'fn f() { raise "E" }\nf()'
    res = run(src, trace=True)
    err(res, "E")
    # a call ended by an error has a call line and no return line
    assert res.trace == ["call f()"], res.trace


@pytest.mark.reqs("R01", "R13", "R16")
def test_edge_r16_r13_uncaught_message_lists_frames_innermost_first(run):
    # frames are `name@line:col` joined by ` <- `, innermost first; the innermost position is the
    # error position, the other frames point at the call's `(` in the caller, the top frame is `main`
    # a non-constant failure keeps this test independent of constant folding (R29)
    src = "let z = 0\nfn h() { 10 / z }\nfn g() { h() }\ng()"
    d = err(run(src), "DIV_ZERO", src, "/")

    def call_frame(name: str, call: str, nth: int) -> str:
        line, col = pos(src, call, nth)
        return f"{name}@{line}:{col + 1}"

    error_line, error_col = pos(src, "/")
    # the first `h()`/`g()` occurrences are the declarations; the calls are the second ones
    expected = " <- ".join([f"h@{error_line}:{error_col}",
                            call_frame("g", "h()", 1),
                            call_frame("main", "g()", 1)])
    assert d.message.strip() == expected, d.message


@pytest.mark.reqs("R11", "R16")
def test_edge_r16_r11_errors_can_be_caught_inside_a_loop(run):
    src = f"""{R.mut} caught = 0
{R.mut} i = 0
while i < 3 {{
  i = i + 1
  try {{ raise "E" }} catch e {{ caught = caught + 1 }}
}}
caught"""
    ok(run(src), value=3)


@pytest.mark.reqs("R02", "R19")
def test_edge_r02_r19_math_on_decimals(run):
    ok(run("min(1.5, 2.5)"), value=dec("1.5"), vtype=Decimal)
    ok(run("max(1.5, 2.5)"), value=dec("2.5"), vtype=Decimal)
    ok(run("abs(-2.50)"), value=Decimal("2.50"), vtype=Decimal)
    ok(run("round(2.665, 2)"), value=R.rounded(dec("2.665"), 2), vtype=Decimal)


@pytest.mark.reqs("R02", "R21")
def test_edge_r02_r21_formatting_decimals(run):
    ok(run("fmt(1234.567, 2)"), value=R.fmt(dec("1234.567"), 2))
    ok(run("fmt(-0.5, 1)"), value=R.fmt(dec("-0.5"), 1))


@pytest.mark.reqs("R02", "R19", "R21")
def test_edge_r19_r21_rounding_then_formatting(run):
    rounded = R.rounded(dec("1234.567"), 2)
    ok(run("fmt(round(1234.567, 2), 1)"), value=R.fmt(rounded, 1))


@pytest.mark.reqs("R02", "R06", "R15", "R22")
def test_edge_r22_r15_sort_with_a_lambda_key(run):
    ok(run("sort([3, 1, 2], |x| 0 - x)"), value=[3, 2, 1])
    # keys of Int and Dec compare numerically with each other
    ok(run("sort([2, 0.5, 1], |x| x)"), value=[dec("0.5"), 1, 2])
    # any other mix of key values is a TYPE_MISMATCH at the name `sort`
    src = 'sort([1, "a"], |x| x)'
    err(run(src), "TYPE_MISMATCH", src, "sort")


@pytest.mark.reqs("R06", "R20", "R22")
def test_edge_r22_r20_sorting_dates(run):
    src = "sort([@2024-03-01, @2023-12-31, @2024-01-01])"
    ok(run(src), value=[date(2023, 12, 31), date(2024, 1, 1), date(2024, 3, 1)])


@pytest.mark.reqs("R06", "R15")
def test_edge_r06_r15_higher_order_functions_over_lists(run):
    ok(run("map(filter([1, 2, 3, 4], |x| x % 2 == 0), |x| x * 10)"), value=[20, 40])
    ok(run("reduce([1, 2, 3], |acc, x| acc + x, 0)"), value=6)


@pytest.mark.reqs("R06", "R11")
def test_edge_r06_r11_for_over_a_list_with_break(run):
    src = f"""{R.mut} total = 0
for x in [1, 2, 3, 4] {{
  if x == 3 {{ break }}
  total = total + x
}}
total"""
    ok(run(src), value=3)


@pytest.mark.reqs("R11", "R27")
def test_edge_r11_r27_unreachable_after_break(run):
    src = "while true {\n  break\n  print(1)\n}"
    res = run(src)
    ok(res, value=None)
    seen = [(d.code, d.severity, d.line, d.col) for d in warnings(res)]
    assert seen == [("UNREACHABLE", "warning", *pos(src, "print"))], seen


@pytest.mark.reqs("R13", "R27")
def test_edge_r13_r27_unreachable_after_return(run):
    src = "fn f() {\n  return 1\n  print(2)\n}\nf()"
    res = run(src)
    ok(res, value=1)
    seen = [(d.code, d.severity) for d in warnings(res)]
    assert seen == [("UNREACHABLE", "warning")], seen
    assert (warnings(res)[0].line, warnings(res)[0].col) == pos(src, "print")


@pytest.mark.reqs("R13", "R28")
def test_edge_r13_r28_trace_of_call_and_return(run):
    res = run("fn f(a) { a + 1 }\nf(2)", trace=True)
    ok(res, value=3)
    assert res.trace == ["call f(2)", "return f -> 3"], res.trace


@pytest.mark.reqs("R15", "R28")
def test_edge_r15_r28_calls_of_lambda_values_appear_in_the_trace(run):
    # a lambda is named `<fn>` in the trace
    res = run("let f = |x| x\nf(1)", trace=True)
    ok(res, value=1)
    assert res.trace == ["call <fn>(1)", "return <fn> -> 1"], res.trace


@pytest.mark.reqs("R17", "R31")
def test_edge_r17_r31_assigning_to_an_input_is_immutable(run):
    src = "x = 1"
    err(run(src, inputs={"x": 2}), "IMMUTABLE", src, "x")


@pytest.mark.reqs("R11", "R17")
def test_edge_r17_r11_a_let_loop_counter_is_immutable(run):
    src = "let i = 0\nwhile i < 1 {\n  i = i + 1\n}"
    err(run(src), "IMMUTABLE", src, "i", 2)
    ok(run("var i = 0\nwhile i < 1 { i = i + 1 }\ni"), value=1)
