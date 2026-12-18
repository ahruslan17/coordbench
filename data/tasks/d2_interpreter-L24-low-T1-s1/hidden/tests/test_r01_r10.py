"""R01-R10: strings, decimals, block comments, interpolation, logical operators, lists, records, nil,
static types, generic collection types, plus one test per graph edge among R01-R10 and their core interfaces.

Every test carries ``reqs(...)`` with all requirement ids it needs (including requirements pulled in by the
coupling graph), so it only runs when all of them are selected.
"""
from decimal import Decimal

import pytest

from oracle import R, dec, err, ok


# ---------------------------------------------------------------- R01 strings

@pytest.mark.reqs("R01")
def test_r01_escapes(run):
    ok(run(r'print("a\nb\t\"c\\")'), output=[R.line("a\nb\t\"c\\")], value=None)
    ok(run(r'print("\u{41}\u{1F600}")'), output=[R.line("A\U0001F600")], value=None)
    # columns count code points: the emoji before the bad `=` is one column
    src = 'let s = "\U0001F600" + = 1'
    err(run(src), "SYNTAX", src, "=", 1)


@pytest.mark.reqs("R01")
def test_r01_invalid_escapes_are_syntax(run):
    src = r'let s = "a\qb"'
    err(run(src), "SYNTAX", src, '"')
    err(run(r'let s = "\u{110000}"'), "SYNTAX")
    err(run(r'let s = "\u{}"'), "SYNTAX")


@pytest.mark.reqs("R01")
def test_r01_len_counts_code_points(run):
    ok(run('print(len("héllo"))'), output=["5"])
    ok(run('print(len(""))'), output=["0"])
    ok(run(r'print(len("\u{1F600}"))'), output=["1"])


@pytest.mark.reqs("R01")
def test_r01_indexing(run):
    ok(run('"abc"[0]'), value="a")
    ok(run('let s = "abc"\ns[2]'), value="c")


@pytest.mark.reqs("R01")
def test_r01_index_out_of_range_is_index_at_the_bracket(run):
    src = 'let s = "abc"\ns[5]'
    err(run(src), "INDEX", src, "[5]")
    # strings never take negative indices, whatever `C["neg_index"]` says for lists (R01 vs R06)
    src = 'let s = "abc"\ns[-1]'
    err(run(src), "INDEX", src, "[-1]")


@pytest.mark.reqs("R01")
def test_r01_concatenation_and_type_mismatch(run):
    ok(run('print("ab" + "cd")'), output=["abcd"])
    err(run('"a" + 1'), "TYPE_MISMATCH")
    err(run('1 + "a"'), "TYPE_MISMATCH")


@pytest.mark.reqs("R01")
def test_r01_comparisons_by_code_points(run):
    ok(run('"Z" < "a"'), value=True)
    ok(run('"abc" == "abc"'), value=True)
    ok(run('"abc" != "abd"'), value=True)
    ok(run('"b" > "a"'), value=True)
    ok(run('"abc" <= "abc"'), value=True)
    ok(run('"a" >= "b"'), value=False)


@pytest.mark.reqs("R01")
def test_r01_python_value_and_top_level_print(run):
    ok(run('let s = "a\\tb"\ns'), value="a\tb", vtype=str)
    ok(run('print("a\\tb")'), output=["a\tb"])
    ok(run('print("")'), output=[""])


# ---------------------------------------------------------------- R02 decimals

@pytest.mark.reqs("R02")
def test_r02_literal_scale_and_printed_form(run):
    ok(run("12.50"), value=dec("12.50"), vtype=Decimal)
    ok(run("print(12.50)"), output=["12.50"])
    ok(run("print(3.10)"), output=["3.10"])
    ok(run("print(0.5)"), output=["0.5"])


@pytest.mark.reqs("R02")
def test_r02_addition_and_subtraction_scale(run):
    ok(run("2.50 + 1.25"), value=R.dec_add(dec("2.50"), dec("1.25")), vtype=Decimal)
    ok(run("print(1.5 + 2.250)"), output=[R.show(R.dec_add(dec("1.5"), dec("2.250")))])
    ok(run("print(5.00 - 1.5)"), output=[R.show(R.dec_sub(dec("5.00"), dec("1.5")))])


@pytest.mark.reqs("R02")
def test_r02_multiplication_scale_is_the_sum(run):
    ok(run("1.5 * 2.5"), value=R.dec_mul(dec("1.5"), dec("2.5")), vtype=Decimal)
    ok(run("print(2.0 * 3.00)"), output=[R.show(R.dec_mul(dec("2.0"), dec("3.00")))])


@pytest.mark.reqs("R02")
def test_r02_division_of_decimals_is_not_allowed(run):
    err(run("4.0 / 2.0"), "TYPE_MISMATCH")


@pytest.mark.reqs("R02")
def test_r02_mixing_int_and_dec_follows_the_rule(run):
    if R.mix_promotes:
        ok(run("1 + 2.5"), value=R.dec_add(R.int_to_dec(1), dec("2.5")), vtype=Decimal)
        ok(run("print(1 * 2.5)"), output=[R.show(R.dec_mul(R.int_to_dec(1), dec("2.5")))])
    else:
        err(run("1 + 2.5"), "TYPE_MISMATCH")
        err(run("1 * 2.5"), "TYPE_MISMATCH")


@pytest.mark.reqs("R02")
def test_r02_comparisons_use_numeric_values(run):
    ok(run("1.50 == 1.5"), value=True)
    ok(run("2.50 < 10.0"), value=True)
    ok(run("2.50 >= 2.5"), value=True)


@pytest.mark.reqs("R01", "R02")
def test_edge_r01_r02_decimal_and_string_printing_side_by_side(run):
    ok(run('print(1.50)'), output=["1.50"])
    ok(run('print("1.50")'), output=["1.50"])
    ok(run('len("1.50")'), value=4)


@pytest.mark.reqs("R02", "R06")
def test_r02_decimal_inside_a_list_is_printed_with_its_scale(run):
    ok(run("print([1.50, 2.0])"), output=["[1.50, 2.0]"])


# ---------------------------------------------------------------- R03 block comments

@pytest.mark.reqs("R03")
def test_r03_inline_block_comment(run):
    ok(run("1 /* mid */ + 2"), value=3)


@pytest.mark.reqs("R03")
def test_r03_multiline_block_comment(run):
    ok(run("let x = 1 + /* a\nb */ 2\nx"), value=3)


@pytest.mark.reqs("R03")
def test_r03_nesting_follows_the_constant(run):
    src = "let x = 1 /* /* */ + 2 */ + 3\nx"
    if R.nested_comments:
        ok(run(src), value=4)
    else:
        err(run(src), "SYNTAX")


@pytest.mark.reqs("R03")
def test_r03_unterminated_comment_is_syntax_at_its_start(run):
    src = "let x = 1 /* oops\nx"
    err(run(src), "SYNTAX", src, "/*")


@pytest.mark.reqs("R03")
def test_r03_comment_between_any_tokens(run):
    ok(run("let/* a */x/* b */=/* c */1\nx"), value=1)


@pytest.mark.reqs("R03")
def test_r03_comment_content_is_ignored(run):
    ok(run('let x = 1 /* "quote " let fn if */\nx'), value=1)


# ---------------------------------------------------------------- R04 interpolation

@pytest.mark.reqs("R01", "R04")
def test_r04_interpolates_the_top_level_printed_form(run):
    ok(run('print("x=${1 + 2}y")'), output=["x=3y"])
    ok(run('print("${true}")'), output=["true"])


@pytest.mark.reqs("R01", "R04")
def test_r04_nested_strings_with_their_own_interpolation(run):
    ok(run(r'print("a${"b${1}"}c")'), output=["ab1c"])
    ok(run(r'print("n=${len("abc")}")'), output=["n=3"])


@pytest.mark.reqs("R01", "R04")
def test_r04_dollar_without_brace_is_literal(run):
    ok(run('print("a$b")'), output=["a$b"])
    ok(run('print("$1")'), output=["$1"])
    ok(run('print("100$")'), output=["100$"])


@pytest.mark.reqs("R01", "R04")
def test_r04_escaped_dollar_is_literal(run):
    ok(run(r'print("\$x")'), output=["$x"])
    ok(run(r'print("\${x}")'), output=["${x}"])


@pytest.mark.reqs("R01", "R04")
def test_r04_unterminated_interpolation_is_syntax_at_the_opening_quote(run):
    # The outer string never closes, and it also contains an unterminated interpolation and a nested
    # quote. Of several syntax errors in one construct the first starting in the source is reported,
    # i.e. the outer string's opening quote (the spec's example: the opening quote wins).
    for src in ('let s = "a${1"', 'let s = "a${1 +"'):
        err(run(src), "SYNTAX", src, '"')


@pytest.mark.reqs("R01", "R04")
def test_r04_error_inside_the_expression_keeps_its_position(run):
    src = 'let z = 0\nlet s = "${1 / z}"\ns'
    err(run(src), "DIV_ZERO", src, "/")


@pytest.mark.reqs("R01", "R04")
def test_r04_expression_may_be_any_expression(run):
    ok(run('print("${2 * 3}")'), output=["6"])
    ok(run('print("${0 - 1}")'), output=["-1"])
    ok(run('print("${true == false}")'), output=["false"])


@pytest.mark.reqs("R01", "R04")
def test_r04_interpolated_string_is_a_string_value(run):
    res = ok(run('let s = "a${1 + 1}"\ns'), value="a2", vtype=str)
    ok(run('print("${"x"}")'), output=["x"])


# ---------------------------------------------------------------- R05 logical operators

@pytest.mark.reqs("R05")
def test_r05_and_or_truth_tables(run):
    for text, value in [
        ("true and true", True),
        ("true and false", False),
        ("false and true", False),
        ("false and false", False),
        ("true or false", True),
        ("false or false", False),
        ("false or true", True),
        ("true or true", True),
    ]:
        ok(run(text), value=value, vtype=bool)


@pytest.mark.reqs("R05")
def test_r05_and_binds_tighter_than_or(run):
    ok(run("true or false and false"), value=True)
    ok(run("false and false or true"), value=True)


@pytest.mark.reqs("R05")
def test_r05_not_precedence(run):
    ok(run("not false"), value=True)
    ok(run("not not true"), value=True)
    ok(run("not true or true"), value=True)
    ok(run("not (true or true)"), value=False)


@pytest.mark.reqs("R05")
def test_r05_and_short_circuits(run):
    ok(run("let z = 0\nfalse and (1 / z == 1)"), value=False)


@pytest.mark.reqs("R05")
def test_r05_or_short_circuits(run):
    ok(run("let z = 0\ntrue or (1 / z == 1)"), value=True)


@pytest.mark.reqs("R05")
def test_r05_right_operand_is_evaluated_when_it_decides(run):
    src = "let z = 0\ntrue and (1 / z == 1)"
    err(run(src), "DIV_ZERO", src, "/")
    src2 = "let z = 0\nfalse or (1 / z == 1)"
    err(run(src2), "DIV_ZERO", src2, "/")


@pytest.mark.reqs("R05")
def test_r05_operands_must_be_bool(run):
    err(run("1 and true"), "TYPE_MISMATCH")
    err(run("false or 1"), "TYPE_MISMATCH")
    err(run("not 1"), "TYPE_MISMATCH")


@pytest.mark.reqs("R05")
def test_r05_result_is_a_python_bool(run):
    ok(run("true and true"), value=True, vtype=bool)
    ok(run("false or false"), value=False, vtype=bool)
    ok(run("not true"), value=False, vtype=bool)


# ---------------------------------------------------------------- R06 lists

@pytest.mark.reqs("R06")
def test_r06_literal_and_printed_form(run):
    ok(run("print([1, 2, 3])"), output=["[1, 2, 3]"])
    ok(run("print([])"), output=["[]"])
    ok(run("[1, 2]"), value=[1, 2], vtype=list)


@pytest.mark.reqs("R06")
def test_r06_len(run):
    ok(run("len([1, 2, 3])"), value=3, vtype=int)
    ok(run("len([])"), value=0, vtype=int)


@pytest.mark.reqs("R06")
def test_r06_indexing_from_zero(run):
    ok(run("[10, 20, 30][0]"), value=10)
    ok(run("let xs = [10, 20, 30]\nxs[2]"), value=30)


@pytest.mark.reqs("R06")
def test_r06_index_out_of_range_is_index_at_the_bracket(run):
    src = "let xs = [1, 2]\nxs[5]"
    err(run(src), "INDEX", src, "[5]")
    err(run("let xs = [1, 2]\nxs[0 - 3]"), "INDEX")


@pytest.mark.reqs("R06")
def test_r06_negative_index_follows_the_constant(run):
    if R.neg_index:
        ok(run("let xs = [10, 20, 30]\nxs[-1]"), value=30)
        ok(run("let xs = [10, 20, 30]\nxs[-3]"), value=10)
    else:
        err(run("let xs = [10, 20, 30]\nxs[-1]"), "INDEX")
    err(run("let xs = [10, 20, 30]\nxs[0 - 4]"), "INDEX")


@pytest.mark.reqs("R06")
def test_r06_slices_are_half_open_and_clamped(run):
    ok(run("let xs = [0, 1, 2, 3, 4]\nxs[1:3]"), value=[1, 2])
    ok(run("let xs = [0, 1, 2, 3, 4]\nxs[:2]"), value=[0, 1])
    ok(run("let xs = [0, 1, 2, 3, 4]\nxs[3:]"), value=[3, 4])
    ok(run("let xs = [0, 1, 2, 3, 4]\nxs[2:99]"), value=[2, 3, 4])
    ok(run("let xs = [0, 1, 2, 3, 4]\nxs[99:]"), value=[])
    ok(run("let xs = [0, 1, 2, 3, 4]\nxs[3:1]"), value=[])


@pytest.mark.reqs("R06")
def test_r06_concatenation_and_equality(run):
    ok(run("[1, 2] + [3]"), value=[1, 2, 3])
    ok(run("[1, 2] == [1, 2]"), value=True)
    ok(run("[1, 2] == [2, 1]"), value=False)
    ok(run("[] == []"), value=True)


@pytest.mark.reqs("R06")
def test_r06_push_returns_a_new_list(run):
    src = "let xs = [1, 2]\nlet ys = push(xs, 3)\nprint(xs)\nprint(ys)"
    ok(run(src), output=["[1, 2]", "[1, 2, 3]"])
    ok(run("let xs = [1]\npush(xs, 2)"), value=[1, 2], vtype=list)


# ---------------------------------------------------------------- R07 records

@pytest.mark.reqs("R01", "R07")
def test_r07_literal_and_printed_form(run):
    ok(run("print({| a: 1, b: 2 |})"), output=["{a: 1, b: 2}"])
    ok(run("let r = {| a: 1, b: 2 |}\nr"), value={"a": 1, "b": 2}, vtype=dict)
    # `{| |}` is a legal empty record
    ok(run("print({| |})"), output=["{}"])
    ok(run("let e = {| |}\ne"), value={}, vtype=dict)


@pytest.mark.reqs("R01", "R07")
def test_r07_field_access(run):
    ok(run("let r = {| a: 1, b: 2 |}\nr.b"), value=2)


@pytest.mark.reqs("R01", "R07")
def test_r07_missing_field_is_field_at_the_name(run):
    src = "let r = {| a: 1 |}\nr.b"
    err(run(src), "FIELD", src, "b")


@pytest.mark.reqs("R01", "R07")
def test_r07_duplicate_field_is_static_redeclared(run):
    src = "let r = {| a: 1, a: 2 |}"
    err(run(src), "REDECLARED", src, "a", 1)


@pytest.mark.reqs("R01", "R07")
def test_r07_with_copies_and_appends_at_the_end(run):
    ok(run('print(with({| a: 1 |}, "b", 2))'), output=["{a: 1, b: 2}"])
    ok(run('print(with({| a: 1, b: 2 |}, "a", 9))'), output=["{a: 9, b: 2}"])
    src = 'let r = {| a: 1 |}\nlet s = with(r, "b", 2)\nr.b'
    err(run(src), "FIELD")


@pytest.mark.reqs("R01", "R07")
def test_r07_equality_ignores_field_order(run):
    ok(run("{| a: 1, b: 2 |} == {| b: 2, a: 1 |}"), value=True)
    ok(run("{| a: 1 |} == {| a: 2 |}"), value=False)


@pytest.mark.reqs("R01", "R07")
def test_r07_fields_keep_insertion_order(run):
    ok(run("print({| b: 1, a: 2 |})"), output=["{b: 1, a: 2}"])
    ok(run("let r = {| b: 1, a: 2 |}\nr"), value={"b": 1, "a": 2})


@pytest.mark.reqs("R01", "R07")
def test_r07_nested_records_print_nested(run):
    ok(run("print({| a: {| b: 1 |} |})"), output=["{a: {b: 1}}"])
    ok(run("let r = {| a: {| b: 1 |} |}\nr.a.b"), value=1)


# ---------------------------------------------------------------- R08 nil and optional access

@pytest.mark.reqs("R08")
def test_r08_nil_literal_and_python_value(run):
    ok(run("print(nil)"), output=["nil"])
    ok(run("nil"), value=None)
    ok(run("nil == nil"), value=True)


@pytest.mark.reqs("R08")
def test_r08_null_coalescing(run):
    ok(run("nil ?? 5"), value=5)
    ok(run("3 ?? 5"), value=3)
    ok(run("nil ?? nil"), value=None)
    # `??` is right-associative and binds more loosely than comparison and arithmetic:
    # `a ?? b ?? c` is `a ?? (b ?? c)` and `nil ?? 1 + 2` is `3`
    ok(run("nil ?? nil ?? 5"), value=5)
    ok(run("nil ?? 1 + 2"), value=3)
    ok(run("3 ?? 1 < 2"), value=3)


@pytest.mark.reqs("R08")
def test_r08_null_coalescing_is_lazy(run):
    ok(run("let z = 0\n1 ?? (1 / z)"), value=1)
    src = "let z = 0\nnil ?? (1 / z)"
    err(run(src), "DIV_ZERO", src, "/")


@pytest.mark.reqs("R05", "R08")
def test_edge_r05_r08_coalescing_with_or(run):
    ok(run("nil ?? false or true"), value=True)
    ok(run("nil ?? (false or true)"), value=True)
    ok(run("nil ?? 1 + 2"), value=3)
    # `??` binds tighter than `and`/`or`: `true and nil ?? true` is `true and (nil ?? true)`.
    # With the other precedence it would try to use `nil` as a `Bool` and raise TYPE_MISMATCH.
    ok(run("true and nil ?? true"), value=True)
    ok(run("false or nil ?? true"), value=True)


@pytest.mark.reqs("R07", "R08")
def test_r08_optional_field_access(run):
    ok(run("let r = {| a: 1 |}\nr?.a"), value=1)
    ok(run("let n = nil\nn?.a"), value=None)


@pytest.mark.reqs("R07", "R08")
def test_r08_plain_access_on_nil_is_nil_access(run):
    # NIL_ACCESS is at the `.`, `[` or `(` that is applied to nil
    src = "let n = nil\nn.a"
    err(run(src), "NIL_ACCESS", src, ".")
    src = "let n = nil\nn()"
    err(run(src), "NIL_ACCESS", src, "(")


@pytest.mark.reqs("R06", "R08")
def test_r08_index_on_nil_is_nil_access(run):
    src = "let n = nil\nn[0]"
    err(run(src), "NIL_ACCESS", src, "[0]")


@pytest.mark.reqs("R08")
def test_r08_no_value_is_not_nil(run):
    err(run("(if false { 1 }) ?? 2"), "NO_VALUE")


@pytest.mark.reqs("R08")
def test_r08_nil_compared_with_other_types_is_a_type_mismatch(run):
    err(run("nil == 1"), "TYPE_MISMATCH")


# ---------------------------------------------------------------- R09 static types

@pytest.mark.reqs("R09")
def test_r09_declared_type_mismatch_is_static(run, check):
    src = "print(1)\nlet x: Int = true"
    res = run(src)
    err(res, "TYPE_MISMATCH", src, "true")
    assert res.output == [] and res.value is None
    assert [d.code for d in check(src) if d.severity == "error"] == ["TYPE_MISMATCH"]


@pytest.mark.reqs("R09")
def test_r09_operator_on_statically_known_types(run):
    # static TYPE_MISMATCH for an operator is reported at the operator
    src = "let a = 1\nlet b = true\na + b"
    err(run(src), "TYPE_MISMATCH", src, "+")


@pytest.mark.reqs("R09")
def test_r09_if_condition_is_checked_statically(run, check):
    src = "if 1 { 2 }"
    err(run(src), "TYPE_MISMATCH", src, "1")
    assert [d.code for d in check(src) if d.severity == "error"] == ["TYPE_MISMATCH"]


@pytest.mark.reqs("R09")
def test_r09_assigned_value_is_checked_against_the_declared_type(run):
    src = f"{R.mut} x: Int = 1\nx = true"
    err(run(src), "TYPE_MISMATCH", src, "true")


@pytest.mark.reqs("R09")
def test_r09_inference_flows_through_variables(run):
    src = "let a = 1\nlet b: Bool = a"
    err(run(src), "TYPE_MISMATCH", src, "a", 1)


@pytest.mark.reqs("R09")
def test_r09_valid_annotations_do_not_change_behaviour(run):
    ok(run("let x: Int = 1 + 2\nx"), value=3)
    ok(run("let b: Bool = true\nb"), value=True)


@pytest.mark.reqs("R09", "R02")
def test_edge_r09_r02_int_is_not_a_dec(run):
    err(run("let d: Dec = 1"), "TYPE_MISMATCH")
    ok(run("let d: Dec = 1.5\nd"), value=dec("1.5"), vtype=Decimal)
    err(run("let i: Int = 1.5"), "TYPE_MISMATCH")


@pytest.mark.reqs("R09", "R08")
def test_edge_r09_r08_nil_type(run):
    ok(run("let n: Nil = nil\nn"), value=None)
    err(run("let n: Nil = 1"), "TYPE_MISMATCH")
    err(run("let b: Bool = nil"), "TYPE_MISMATCH")


# ---------------------------------------------------------------- R10 generic collection types

@pytest.mark.reqs("R09", "R10", "R06")
def test_r10_list_annotation_accepts_matching_elements(run):
    ok(run("let xs: List[Int] = [1, 2]\nxs"), value=[1, 2], vtype=list)
    ok(run("let xs: List[Int] = []\nlen(xs)"), value=0)


@pytest.mark.reqs("R09", "R10", "R06")
def test_r10_mixed_elements_are_a_static_mismatch(run):
    src = "let xs: List[Int] = [1, true]"
    err(run(src), "TYPE_MISMATCH", src, "true")


@pytest.mark.reqs("R09", "R10", "R06")
def test_r10_the_first_offending_element_is_reported(run):
    src = "let xs: List[Int] = [1, 2, true, false]"
    err(run(src), "TYPE_MISMATCH", src, "true")


@pytest.mark.reqs("R09", "R10", "R06")
def test_r10_nested_list_types(run):
    ok(run("let xs: List[List[Int]] = [[1], [2, 3]]\nxs"), value=[[1], [2, 3]])
    err(run("let xs: List[List[Int]] = [[1], [true]]"), "TYPE_MISMATCH")


@pytest.mark.reqs("R09", "R10", "R06", "R01")
def test_r10_nested_string_lists(run):
    ok(run('let xs: List[List[Str]] = [["a"], ["b"]]\nxs'), value=[["a"], ["b"]])
    err(run('let xs: List[List[Str]] = [["a"], [1]]'), "TYPE_MISMATCH")


@pytest.mark.reqs("R09", "R10", "R07")
def test_r10_record_annotation_requires_uniform_fields(run):
    ok(run("let r: Rec[Int] = {| a: 1, b: 2 |}\nr.a"), value=1)
    err(run("let r: Rec[Int] = {| a: 1, b: true |}"), "TYPE_MISMATCH")
    # `List`/`Rec` may be written without type arguments (any element/field type)
    ok(run("let r: Rec = {| a: 1, b: true |}\nr.b"), value=True)


@pytest.mark.reqs("R09", "R10", "R06")
def test_r10_plain_list_annotation_has_no_element_constraint(run):
    ok(run("let xs: List = [1, true]\nxs"), value=[1, True])


@pytest.mark.reqs("R09", "R10", "R06")
def test_r10_mismatch_is_static_and_prevents_the_run(run, check):
    src = "print(1)\nlet xs: List[Int] = [true]"
    res = run(src)
    err(res, "TYPE_MISMATCH")
    assert res.output == [] and res.value is None
    assert [d.code for d in check(src) if d.severity == "error"] == ["TYPE_MISMATCH"]


# ---------------------------------------------------------------- edges among R01-R10 and with core

@pytest.mark.reqs("R01", "R04")
def test_edge_r01_r04_interpolation_uses_the_string_printed_form(run):
    ok(run('print("${"a\\tb"}")'), output=["a\tb"])
    ok(run('let s = "x${"y"}"\ns'), value="xy", vtype=str)


@pytest.mark.reqs("R01", "R06")
def test_edge_r01_r06_strings_inside_lists_are_printed_quoted(run):
    ok(run(r'print(["a\nb", "q\"q"])'), output=[R.show(["a\nb", 'q"q'])])


@pytest.mark.reqs("R01", "R07")
def test_edge_r01_r07_strings_inside_records_are_printed_quoted(run):
    ok(run(r'print({| s: "a\nb" |})'), output=[R.show({"s": "a\nb"})])


@pytest.mark.reqs("R01", "R05")
def test_edge_r01_r05_strings_are_not_conditions(run):
    err(run('if "" { 1 }'), "TYPE_MISMATCH")
    err(run('"" and true'), "TYPE_MISMATCH")


@pytest.mark.reqs("R09", "R06")
def test_edge_r09_r06_list_type_is_not_a_bool(run):
    err(run("let xs = [1]\nlet b: Bool = xs"), "TYPE_MISMATCH")
    ok(run("let xs: List = [1]\nlet ys: List = xs\nys"), value=[1])


@pytest.mark.reqs("R09", "R07")
def test_edge_r09_r07_record_type_is_not_a_bool(run):
    err(run("let r = {| a: 1 |}\nlet b: Bool = r"), "TYPE_MISMATCH")


@pytest.mark.reqs("R09", "R10")
def test_edge_r09_r10_generic_list_is_not_a_bool(run):
    err(run("let xs: List[Int] = [1]\nlet b: Bool = xs"), "TYPE_MISMATCH")


@pytest.mark.reqs("R04", "R06")
def test_edge_r04_r06_interpolation_of_a_list(run):
    ok(run('print("xs=${[1, 2]}")'), output=["xs=[1, 2]"])


@pytest.mark.reqs("R04", "R07")
def test_edge_r04_r07_interpolation_of_a_record(run):
    ok(run('print("r=${ {| a: 1 |} }")'), output=["r={a: 1}"])


@pytest.mark.reqs("R01", "R08")
def test_edge_r01_r08_nil_is_not_a_string(run):
    err(run('nil + "a"'), "TYPE_MISMATCH")
    err(run('"a" + nil'), "TYPE_MISMATCH")


@pytest.mark.reqs("R02", "R05")
def test_edge_r02_r05_decimals_are_not_conditions(run):
    err(run("if 1.5 { 1 }"), "TYPE_MISMATCH")


@pytest.mark.reqs("R01")
def test_edge_core_r01_if_expression_yields_a_string(run):
    ok(run('if true { "a" } else { "b" }'), value="a", vtype=str)


@pytest.mark.reqs("R06")
def test_edge_core_r06_if_expression_inside_a_list(run):
    ok(run("[if true { 1 } else { 2 }, 3]"), value=[1, 3])


@pytest.mark.reqs("R01", "R07")
def test_edge_core_r07_if_expression_inside_a_record(run):
    ok(run("let r = {| a: if false { 1 } else { 2 } |}\nr.a"), value=2)


def test_edge_core_blocks_and_arithmetic(run):
    ok(run("let x = { 1 + 2 }\nx * 2"), value=6)
