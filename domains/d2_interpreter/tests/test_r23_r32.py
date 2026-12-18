"""R23-R32: imports, visibility, formatting, error recovery, warnings, tracing, constant folding,
host functions, inputs and assertions, plus one test per coupling edge that involves R23-R32.

Expected values come from ``formulas.Rules`` (sampled rules such as the rounding rule, the input
type set and ``max_errors``/``assert_mode``) or from literal facts of the spec text.  Tests that need
another requirement carry it in ``reqs(...)`` too; tests that a requirement changes the meaning of
carry ``absent(...)``.
"""
from datetime import date
from decimal import Decimal

import pytest

from oracle import R, dec, err, errors, ok, pos, warnings


def _first_error(res):
    errs = errors(res)
    assert errs, f"expected an error, got output={res.output!r} diagnostics={res.diagnostics!r}"
    return errs[0]


def _error_codes(diags):
    return [d.code for d in diags if d.severity == "error"]


def _formatted(interp, src: str) -> str:
    return interp.format_source(R.mapped(src))


# ---------------------------------------------------------------- R23 imports

@pytest.mark.reqs("R23")
@pytest.mark.absent("R24")
def test_r23_import_binds_all_top_level_names(pkg):
    files = {"mod": R.mapped("let a = 1\nlet b = 2")}
    res = pkg.Interpreter(files=files).run(R.mapped('import "mod"\na + b'))
    ok(res, value=3)


@pytest.mark.reqs("R23", "R24")
def test_r23_import_with_visibility_binds_only_exported_names(pkg):
    files = {"mod": R.mapped("pub let a = 1\npub let b = 2\nlet c = 3")}
    res = pkg.Interpreter(files=files).run(R.mapped('import "mod"\na + b'))
    ok(res, value=3)


@pytest.mark.reqs("R23")
def test_r23_a_module_runs_once_per_run(pkg):
    files = {"lib": R.mapped('print("loaded")'),
             "a": R.mapped('import "lib"'),
             "b": R.mapped('import "lib"')}
    src = R.mapped('import "a"\nimport "b"\n1')
    res = pkg.Interpreter(files=files).run(src)
    ok(res, value=1)
    assert res.output == ["loaded"], res.output


@pytest.mark.reqs("R23")
def test_r23_unknown_module_is_static_import_at_the_string(pkg):
    src = R.mapped('import "nope"')
    interp = pkg.Interpreter(files={"mod": R.mapped("let a = 1")})
    diags = interp.check(src)
    d = [x for x in diags if x.severity == "error"][0]
    assert d.code == "IMPORT"
    assert (d.line, d.col) == pos(src, '"nope"')
    res = interp.run(src)
    err(res, "IMPORT", src, '"nope"')
    assert res.value is None and res.output == []


@pytest.mark.reqs("R23")
def test_r23_a_cycle_is_import_cycle_at_the_closing_import(pkg):
    mod_a = R.mapped('import "b"')
    mod_b = R.mapped('import "a"')
    src = R.mapped('import "a"')
    diags = pkg.Interpreter(files={"a": mod_a, "b": mod_b}).check(src)
    d = [x for x in diags if x.severity == "error"][0]
    assert d.code == "IMPORT_CYCLE"
    assert d.file == "b", d.file
    line, col = pos(mod_b, "import")
    assert (d.line, d.col) == (line, col)


@pytest.mark.reqs("R23")
def test_r23_diagnostics_inside_a_module_carry_its_file_name(pkg):
    interp = pkg.Interpreter(files={"mod": R.mapped("y")})
    diags = interp.check(R.mapped('import "mod"'))
    d = [x for x in diags if x.severity == "error"][0]
    assert d.code == "UNDEFINED"
    assert d.file == "mod", d.file
    assert (d.line, d.col) == pos("y", "y")
    # a syntax error inside a module carries the module's file name too
    interp = pkg.Interpreter(files={"mod": R.mapped("let a = = 1")})
    d = [x for x in interp.check(R.mapped('import "mod"')) if x.severity == "error"][0]
    assert d.code == "SYNTAX" and d.file == "mod", (d.code, d.file)


@pytest.mark.reqs("R13", "R23")
@pytest.mark.absent("R24")
def test_r23_an_imported_function_is_callable(pkg):
    files = {"mod": R.mapped("fn twice(x) { x * 2 }")}
    res = pkg.Interpreter(files=files).run(R.mapped('import "mod"\ntwice(4)'))
    ok(res, value=8)


@pytest.mark.reqs("R13", "R23", "R24")
def test_r23_an_imported_pub_function_is_callable(pkg):
    files = {"mod": R.mapped("pub fn twice(x) { x * 2 }")}
    res = pkg.Interpreter(files=files).run(R.mapped('import "mod"\ntwice(4)'))
    ok(res, value=8)


# ---------------------------------------------------------------- R24 visibility

@pytest.mark.reqs("R23", "R24")
def test_r24_only_pub_names_are_imported(pkg):
    files = {"mod": R.mapped("pub let exported = 7\nlet hidden = 8")}
    res = pkg.Interpreter(files=files).run(R.mapped('import "mod"\nexported'))
    ok(res, value=7)


@pytest.mark.reqs("R23", "R24")
def test_r24_private_access_is_undefined(pkg):
    files = {"mod": R.mapped("pub let exported = 7\nlet hidden = 8")}
    src = R.mapped('import "mod"\nhidden')
    res = pkg.Interpreter(files=files).run(src)
    err(res, "UNDEFINED", src, "hidden")


@pytest.mark.reqs("R23", "R24")
def test_r24_a_module_may_use_its_own_private_names(pkg):
    files = {"mod": R.mapped("let secret = 40\npub let answer = secret + 2")}
    res = pkg.Interpreter(files=files).run(R.mapped('import "mod"\nanswer'))
    ok(res, value=42)


@pytest.mark.reqs("R13", "R23", "R24")
def test_r24_pub_function_is_exported(pkg):
    files = {"mod": R.mapped("fn private_helper(x) { x + 1 }\npub fn api(x) { private_helper(x) }")}
    res = pkg.Interpreter(files=files).run(R.mapped('import "mod"\napi(4)'))
    ok(res, value=5)


@pytest.mark.reqs("R13", "R23", "R24")
def test_r24_private_function_is_not_imported(pkg):
    files = {"mod": R.mapped("fn helper(x) { x + 1 }\npub let value = 1")}
    src = R.mapped('import "mod"\nhelper(1)')
    res = pkg.Interpreter(files=files).run(src)
    err(res, "UNDEFINED", src, "helper")


@pytest.mark.reqs("R23", "R24")
def test_r24_private_name_stays_undefined_after_a_public_import(pkg):
    files = {"mod": R.mapped("pub let shown = 1\nlet hidden = 2")}
    src = R.mapped('import "mod"\nlet x = shown\nhidden')
    res = pkg.Interpreter(files=files).run(src)
    err(res, "UNDEFINED", src, "hidden")


# ---------------------------------------------------------------- R25 formatter

def test_r25_canonical_layout_of_operators_and_commas(interp):
    assert _formatted(interp, "let x = 1+2*3") == R.mapped("let x = 1 + 2 * 3") + "\n"
    assert _formatted(interp, "print(1,2,3)") == "print(1, 2, 3)\n"


def test_r25_statements_are_on_their_own_lines(interp):
    out = _formatted(interp, "let x = 1; let y = 2")
    assert out == R.mapped("let x = 1") + "\n" + R.mapped("let y = 2") + "\n", out
    assert not out.endswith("\n\n")
    # a blank line in the source is kept (multiple ones collapse to at most one)
    out = _formatted(interp, "let x = 1\n\n\nlet y = 2")
    assert out == R.mapped("let x = 1") + "\n\n" + R.mapped("let y = 2") + "\n", out


def test_r25_blocks_are_indented_four_spaces(interp):
    # `{` closes the line that starts the construct, `}` is on its own line and `} else {` stays one line
    src = "if true {\n1\n} else {\n2\n}"
    expected = R.mapped("if true {") + "\n    1\n" + R.mapped("} else {") + "\n    2\n}\n"
    out = _formatted(interp, src)
    assert out == expected, out
    assert out.endswith("\n") and not out.endswith("\n\n"), out
    lines = out.split("\n")[:-1]
    assert all(not ln.endswith(" ") and not ln.endswith("\t") for ln in lines), out


def test_r25_formatting_is_idempotent(interp):
    snippets = [
        "let x = 1+2*3",
        "print(1,2,3)",
        "let x = 1; let y = 2",
        "if true { let y = 1 } else { 2 }",
        "# top\nlet x = (1+2)*3 # trailing\nx",
        "",
    ]
    for src in snippets:
        once = _formatted(interp, src)
        assert interp.format_source(once) == once, src


def test_r25_formatted_program_behaves_like_the_original(interp):
    snippets = [
        "let x = 1+2*3\nx",
        "let x = (1+2)*3\nprint(x)\nx",
        "if true { 1 } else { 2 }",
        "let x = 1; let y = 2; x + y",
    ]
    for src in snippets:
        original = interp.run(R.mapped(src))
        formatted = interp.run(interp.format_source(R.mapped(src)))
        assert formatted.value == original.value, src
        assert formatted.output == original.output, src
        assert [d.code for d in errors(formatted)] == [d.code for d in errors(original)], src


def test_r25_comments_are_kept(interp):
    src = "# top\nlet x = 1 # trailing\nx"
    out = _formatted(interp, src)
    assert "# top" in out and "# trailing" in out, out
    formatted = interp.run(out)
    ok(formatted, value=1)


def test_r25_a_source_with_a_syntax_error_is_returned_unchanged(interp):
    src = R.mapped("let x = = 1")
    assert interp.format_source(src) == src
    src = R.mapped("let x = = 1\nprint(1")
    assert interp.format_source(src) == src


# ---------------------------------------------------------------- R26 error recovery

@pytest.mark.reqs("R26")
def test_r26_several_syntax_errors_are_reported(check):
    src = "let a = = 1\nlet b = = 2\n3"
    diags = check(src)
    assert _error_codes(diags) == ["SYNTAX", "SYNTAX"], [d.code for d in diags]


@pytest.mark.reqs("R26")
def test_r26_each_syntax_error_is_at_its_own_position(check):
    src = "let a = = 1\nlet b = = 2\n3"
    diags = [d for d in check(src) if d.severity == "error"]
    assert [(d.line, d.col) for d in diags] == [pos(src, "= 1"), pos(src, "= 2")], \
        [(d.line, d.col) for d in diags]


@pytest.mark.reqs("R26")
def test_r26_syntax_errors_are_capped_by_max_errors(check):
    n = R.C["max_errors"] + 2
    src = "\n".join(f"let v{i} = = {i}" for i in range(n))
    diags = [d for d in check(src) if d.severity == "error"]
    assert len(diags) == R.C["max_errors"], (len(diags), R.C["max_errors"])
    assert all(d.code == "SYNTAX" for d in diags)


@pytest.mark.reqs("R26")
def test_r26_static_syntax_errors_block_the_run(run):
    src = "print(1)\nlet a = = 1"
    res = run(src)
    err(res, "SYNTAX")
    assert res.value is None and res.output == []
    assert _error_codes(res.diagnostics) == ["SYNTAX"]


# ---------------------------------------------------------------- R27 warnings

@pytest.mark.reqs("R27")
def test_r27_unused_var_is_warned_at_the_declaration(run):
    src = "let unused = 1"
    res = run(src)
    assert not errors(res)
    seen = [(d.code, d.severity, d.line, d.col) for d in warnings(res)]
    assert seen == [("UNUSED_VAR", "warning", *pos(src, "unused"))], seen


@pytest.mark.reqs("R27")
def test_r27_names_starting_with_an_underscore_are_exempt(run):
    res = run("let _unused = 1\nlet _also_unused = 2")
    assert not [d for d in warnings(res) if d.code == "UNUSED_VAR"], [d.code for d in warnings(res)]


@pytest.mark.reqs("R27")
def test_r27_a_read_variable_has_no_warning(run):
    res = run("let x = 1\nx + 1")
    assert not [d for d in warnings(res) if d.code == "UNUSED_VAR"], [d.code for d in warnings(res)]
    ok(res, value=2)


@pytest.mark.reqs("R13", "R27")
def test_r27_unreachable_statement_after_return(run):
    src = "fn f() {\n  return 1\n  print(2)\n}\nf()"
    res = run(src)
    ok(res, value=1)
    seen = [(d.code, d.severity, d.line, d.col) for d in warnings(res)]
    assert seen == [("UNREACHABLE", "warning", *pos(src, "print"))], seen


@pytest.mark.reqs("R11", "R27")
def test_r27_unreachable_statement_after_break_and_continue(run):
    src = f"""{R.mut} i = 0
while i < 2 {{
  i = i + 1
  break
  print(1)
}}
{R.mut} j = 0
while j < 2 {{
  j = j + 1
  continue
  print(2)
}}"""
    res = run(src)
    ok(res, value=None)
    seen = [(d.code, d.line, d.col) for d in warnings(res)]
    assert seen == [("UNREACHABLE", *pos(src, "print", 0)),
                    ("UNREACHABLE", *pos(src, "print", 1))], seen


@pytest.mark.reqs("R27")
def test_r27_warnings_do_not_block_the_run(run):
    res = run("let unused = 1\nprint(2)")
    assert not errors(res)
    ok(res, value=None, output=["2"])


@pytest.mark.reqs("R27")
def test_r27_diagnostics_are_sorted_with_a_runtime_error(run):
    src = "let unused = 1\nprint(2)\nlet z = 0\n10 / z"
    res = run(src)
    err(res, "DIV_ZERO", src, "/")
    got = [(d.line, d.col) for d in res.diagnostics]
    assert got == sorted(got), got
    assert [d.code for d in res.diagnostics] == ["UNUSED_VAR", "DIV_ZERO"], \
        [d.code for d in res.diagnostics]


# ---------------------------------------------------------------- R28 tracing

@pytest.mark.reqs("R01", "R13", "R28")
def test_r28_call_and_return_lines_use_printed_forms(run):
    res = run('fn f(a) { a }\nf("x")', trace=True)
    ok(res, value="x")
    assert res.trace == ["call f(x)", "return f -> x"], res.trace
    res = run("fn g(n) { n + 1 }\ng(2)", trace=True)
    ok(res, value=3)
    assert res.trace == ["call g(2)", "return g -> 3"], res.trace


@pytest.mark.reqs("R13", "R28")
def test_r28_nested_calls_are_recorded_in_execution_order(run):
    src = "fn g(x) { x + 1 }\nfn f(x) { g(x) * 2 }\nf(3)"
    res = run(src, trace=True)
    ok(res, value=8)
    assert res.trace == ["call f(3)", "call g(3)", "return g -> 4", "return f -> 8"], res.trace


@pytest.mark.reqs("R13", "R28")
def test_r28_trace_is_empty_without_trace_true(run):
    res = run("fn f(a) { a + 1 }\nf(2)")
    ok(res, value=3)
    assert res.trace == [], res.trace
    assert run("print(1)", trace=True).trace == []


@pytest.mark.reqs("R06", "R15", "R28")
def test_r28_builtin_functions_are_not_traced(run):
    res = run("map([1], |x| x + 1)", trace=True)
    ok(res, value=[2])
    assert res.trace == ["call <fn>(1)", "return <fn> -> 2"], res.trace


@pytest.mark.reqs("R15", "R28")
def test_r28_a_lambda_is_named_fn_in_the_trace(run):
    res = run("let f = |x| x\nf(1)", trace=True)
    ok(res, value=1)
    assert res.trace == ["call <fn>(1)", "return <fn> -> 1"], res.trace


@pytest.mark.reqs("R13", "R28")
def test_r28_a_call_with_no_value_has_no_arrow(run):
    res = run("fn g() { return }\ng()", trace=True)
    ok(res, value=None)
    assert res.trace == ["call g()", "return g"], res.trace


@pytest.mark.reqs("R01", "R13", "R16", "R28")
def test_r28_a_call_ended_by_an_error_has_no_return_line(run):
    res = run('fn f() { raise "E" }\nf()', trace=True)
    err(res, "E")
    assert res.trace == ["call f()"], res.trace


@pytest.mark.reqs("R06", "R13", "R28")
def test_r28_arguments_use_nested_printed_forms(run):
    res = run("fn f(xs) { len(xs) }\nf([1, 2])", trace=True)
    ok(res, value=2)
    assert res.trace == ["call f([1, 2])", "return f -> 2"], res.trace


# ---------------------------------------------------------------- R29 constant folding

@pytest.mark.reqs("R29")
def test_r29_static_div_zero_is_at_the_operator(check, run):
    src = "1 / 0"
    diags = check(src)
    assert _error_codes(diags) == ["DIV_ZERO"]
    d = [x for x in diags if x.severity == "error"][0]
    assert (d.line, d.col) == pos(src, "/")
    err(run(src), "DIV_ZERO", src, "/")


@pytest.mark.reqs("R29")
def test_r29_static_remainder_by_zero_is_at_the_operator(check):
    src = "7 % 0"
    diags = check(src)
    assert _error_codes(diags) == ["DIV_ZERO"]
    d = [x for x in diags if x.severity == "error"][0]
    assert (d.line, d.col) == pos(src, "%")


@pytest.mark.reqs("R29")
def test_r29_static_overflow_is_at_the_operator(check):
    src = "9223372036854775807 + 1"
    diags = check(src)
    assert _error_codes(diags) == ["OVERFLOW"]
    d = [x for x in diags if x.severity == "error"][0]
    assert (d.line, d.col) == pos(src, "+")
    src = "9223372036854775807 * 2"
    d = [x for x in check(src) if x.severity == "error"][0]
    assert d.code == "OVERFLOW" and (d.line, d.col) == pos(src, "*")


@pytest.mark.reqs("R29")
def test_r29_non_constant_expressions_are_not_reported_statically(check, run):
    for src in ("let x = 0\n1 / x", "let x = 2\n1 / (x - 2)"):
        assert "DIV_ZERO" not in _error_codes(check(src)), src
    src = "let x = 0\n1 / x"
    err(run(src), "DIV_ZERO", src, "/")


@pytest.mark.reqs("R29")
def test_r29_a_constant_subexpression_is_folded(check):
    src = "let x = 2\nx + 1 / 0"
    diags = [d for d in check(src) if d.severity == "error"]
    assert [d.code for d in diags] == ["DIV_ZERO"]
    assert (diags[0].line, diags[0].col) == pos(src, "/")
    src = "(2 * 3) + (1 / 0)"
    d = [x for x in check(src) if x.severity == "error"][0]
    assert d.code == "DIV_ZERO" and (d.line, d.col) == pos(src, "/")


@pytest.mark.reqs("R29")
def test_r29_a_static_fold_error_blocks_the_run(run):
    src = "print(1)\n1 / 0"
    res = run(src)
    err(res, "DIV_ZERO", src, "/")
    assert res.value is None and res.output == []


# ---------------------------------------------------------------- R30 host functions

@pytest.mark.reqs("R30")
def test_r30_int_conversion_both_ways(interp):
    seen = {}

    def double(v):
        seen["v"] = v
        return v * 2

    interp.register_host("double", double, "(Int) -> Int")
    res = interp.run(R.mapped("double(21)"))
    ok(res, value=42, vtype=int)
    assert seen["v"] == 21 and type(seen["v"]) is int


@pytest.mark.reqs("R30")
def test_r30_bool_conversion_both_ways(interp):
    seen = {}

    def negate(v):
        seen["v"] = v
        return not v

    interp.register_host("negate", negate, "(Bool) -> Bool")
    res = interp.run(R.mapped("negate(true)"))
    ok(res, value=False, vtype=bool)
    assert seen["v"] is True and type(seen["v"]) is bool


@pytest.mark.reqs("R01", "R30")
def test_r30_string_conversion_both_ways(interp):
    seen = {}

    def shout(s):
        seen["v"] = s
        return s + "!"

    interp.register_host("shout", shout, "(Str) -> Str")
    res = interp.run(R.mapped('shout("hi")'))
    ok(res, value="hi!")
    assert seen["v"] == "hi" and type(seen["v"]) is str


@pytest.mark.reqs("R06", "R30")
def test_r30_list_conversion_both_ways(interp):
    seen = {}

    def total(xs):
        seen["v"] = xs
        return sum(xs)

    interp.register_host("total", total, "(List) -> Int")
    res = interp.run(R.mapped("total([1, 2, 3])"))
    ok(res, value=6, vtype=int)
    assert seen["v"] == [1, 2, 3] and type(seen["v"]) is list


@pytest.mark.reqs("R30")
def test_r30_arity_error_is_at_the_call(interp):
    interp.register_host("double", lambda v: v * 2, "(Int) -> Int")
    src = R.mapped("double(1, 2)")
    res = interp.run(src)
    err(res, "ARITY", src, "(")


@pytest.mark.reqs("R30")
def test_r30_wrong_argument_type_is_a_type_mismatch(interp):
    interp.register_host("double", lambda v: v * 2, "(Int) -> Int")
    src = R.mapped("double(true)")
    err(interp.run(src), "TYPE_MISMATCH", src, "(")


@pytest.mark.reqs("R30")
def test_r30_a_host_exception_becomes_host_error(interp):
    def boom(v):
        raise ValueError("nope")

    interp.register_host("boom", boom, "(Int) -> Int")
    src = R.mapped("boom(1)")
    res = interp.run(src)                 # must not raise
    err(res, "HOST_ERROR", src, "(")
    assert res.value is None


@pytest.mark.reqs("R30")
def test_r30_a_wrong_result_type_is_a_host_error(interp):
    interp.register_host("bad", lambda v: "not an int", "(Int) -> Int")
    src = R.mapped("bad(1)")
    res = interp.run(src)
    err(res, "HOST_ERROR", src, "(")


@pytest.mark.reqs("R28", "R30")
def test_edge_r28_r30_host_calls_are_not_traced(interp):
    interp.register_host("double", lambda v: v * 2, "(Int) -> Int")
    res = interp.run(R.mapped("double(21)"), trace=True)
    ok(res, value=42)
    assert res.trace == [], res.trace


# ---------------------------------------------------------------- R31 inputs

@pytest.mark.reqs("R31")
def test_r31_int_and_bool_inputs(run):
    ok(run("n + 1", inputs={"n": 41}), value=42, vtype=int)
    ok(run("b", inputs={"b": True}), value=True, vtype=bool)


@pytest.mark.reqs("R01", "R31")
def test_r31_string_input(run):
    ok(run('s + "!"', inputs={"s": "hi"}), value="hi!")


@pytest.mark.reqs("R02", "R31")
def test_r31_decimal_input(run):
    ok(run("d + 0.5", inputs={"d": dec("1.5")}), value=dec("2.0"), vtype=Decimal)


@pytest.mark.reqs("R06", "R31")
def test_r31_list_input(run):
    ok(run("xs + [3]", inputs={"xs": [1, 2]}), value=[1, 2, 3])
    ok(run("len(xs)", inputs={"xs": []}), value=0)


@pytest.mark.reqs("R07", "R31")
def test_r31_record_input(run):
    ok(run("r.a", inputs={"r": {"a": 1}}), value=1)


@pytest.mark.reqs("R20", "R31")
def test_r31_date_input(run):
    ok(run("add_days(d, 1)", inputs={"d": date(2024, 2, 28)}), value=date(2024, 2, 29))


@pytest.mark.reqs("R31")
def test_r31_a_disallowed_input_type_is_an_input_diagnostic(run):
    for bad in (1.5, None, object()):
        res = run("print(1)", inputs={"x": bad})
        d = _first_error(res)
        assert d.code == "INPUT"
        assert d.file == "<inputs>"
        assert (d.line, d.col) == (1, 1)
        assert res.value is None and res.output == []


@pytest.mark.reqs("R31")
def test_r31_assigning_to_an_input_is_immutable(run):
    src = "x = 1"
    err(run(src, inputs={"x": 2}), "IMMUTABLE", src, "x")


# ---------------------------------------------------------------- R32 assertions

@pytest.mark.reqs("R01", "R32")
def test_r32_a_passing_assertion_is_silent(run):
    res = run('assert true, "ok"')
    ok(res, value=None)
    assert not res.diagnostics


@pytest.mark.reqs("R01", "R32")
def test_r32_a_failed_assertion_is_at_the_keyword_with_its_message(run):
    src = 'assert false, "boom"'
    d = err(run(src), "ASSERT", src, "assert")
    assert d.message == "boom"
    # the message is exactly the given text: no call-stack frames are appended
    assert "@" not in d.message and " <- " not in d.message, d.message


@pytest.mark.reqs("R01", "R32")
def test_r32_the_message_is_exactly_the_given_text(run):
    src = 'assert false, "E@1:1 <- main@2:3"'
    d = err(run(src), "ASSERT", src, "assert")
    assert d.message == "E@1:1 <- main@2:3", d.message


@pytest.mark.reqs("R01", "R32")
def test_r32_a_failed_assertion_follows_the_sampled_mode(run):
    src = 'assert false, "m"\nprint(2)'
    res = run(src)
    assert any(d.code == "ASSERT" for d in res.diagnostics)
    if R.C["assert_mode"] == "continue":
        assert res.output == ["2"], res.output
        assert res.value is None
    else:
        assert res.output == [], res.output
        assert res.value is None


@pytest.mark.reqs("R01", "R32")
def test_r32_condition_must_be_a_bool(run):
    src = 'assert 1, "m"'
    err(run(src), "TYPE_MISMATCH", src, "assert")


@pytest.mark.reqs("R01", "R13", "R32")
def test_r32_an_assertion_inside_a_function_follows_the_mode(run):
    src = 'fn f() {\n  assert false, "inner"\n}\nprint(1)\nf()\nprint(2)'
    res = run(src)
    d = err(res, "ASSERT", src, "assert")
    assert d.message == "inner"
    if R.C["assert_mode"] == "continue":
        assert res.output == ["1", "2"], res.output
    else:
        assert res.output == ["1"], res.output
        assert res.value is None


# ---------------------------------------------------------------- edge tests involving R23-R32

@pytest.mark.reqs("R01", "R25")
def test_edge_r01_r25_formatted_program_preserves_strings(interp):
    src = R.mapped('let s = "a" + "b"\nprint(s)')
    out = interp.format_source(src)
    ok(interp.run(src), value=None, output=["ab"])
    ok(interp.run(out), value=None, output=["ab"])
    assert interp.format_source(out) == out


@pytest.mark.reqs("R03", "R25")
def test_edge_r03_r25_block_comments_are_kept(interp):
    src = R.mapped("/* note */\nlet x = 1\nx")
    out = interp.format_source(src)
    assert "/* note */" in out, out
    ok(interp.run(out), value=1)
    assert interp.format_source(out) == out


@pytest.mark.reqs("R01", "R04", "R25")
def test_edge_r04_r25_interpolation_is_formatted_like_code(interp):
    src = R.mapped('print("v=${1+2}")')
    out = interp.format_source(src)
    ok(interp.run(src), value=None, output=["v=3"])
    ok(interp.run(out), value=None, output=["v=3"])
    assert interp.format_source(out) == out


@pytest.mark.reqs("R09", "R29")
def test_edge_r09_r29_static_folding_with_annotations(check, run):
    ok(run("let x: Int = 2 * 3\nx"), value=6, vtype=int)
    src = "let x: Int = 1 / 0"
    diags = [d for d in check(src) if d.severity == "error"]
    assert [d.code for d in diags] == ["DIV_ZERO"]
    assert (diags[0].line, diags[0].col) == pos(src, "/")


@pytest.mark.reqs("R09", "R31")
def test_edge_r09_r31_an_annotated_input_keeps_its_type(run):
    ok(run("let x: Int = n\nx", inputs={"n": 5}), value=5, vtype=int)
    res = run("let x: Int = b\nx", inputs={"b": True})
    assert _first_error(res).code == "TYPE_MISMATCH"


@pytest.mark.reqs("R09", "R30")
def test_edge_r09_r30_a_host_result_fits_an_annotation(interp):
    interp.register_host("forty", lambda: 42, "() -> Int")
    ok(interp.run(R.mapped("let x: Int = forty()\nx")), value=42, vtype=int)

    def boom():
        raise RuntimeError("host")

    interp.register_host("boom", boom, "() -> Int")
    res = interp.run(R.mapped("boom()"))
    assert _first_error(res).code == "HOST_ERROR"


@pytest.mark.reqs("R23", "R24")
def test_edge_r23_r24_a_module_uses_private_names_and_exports_public_ones(pkg):
    files = {"mod": R.mapped("let secret = 40\npub let answer = secret + 2")}
    interp = pkg.Interpreter(files=files)
    ok(interp.run(R.mapped('import "mod"\nanswer')), value=42)
    src = R.mapped('import "mod"\nsecret')
    err(interp.run(src), "UNDEFINED", src, "secret")


@pytest.mark.reqs("R23", "R27")
def test_edge_r23_r27_warnings_in_a_module_carry_its_file(pkg):
    files = {"mod": R.mapped("let unused = 1")}
    res = pkg.Interpreter(files=files).run(R.mapped('import "mod"\n1'))
    seen = [(d.code, d.severity, d.file) for d in warnings(res)]
    assert ("UNUSED_VAR", "warning", "mod") in seen, seen


@pytest.mark.reqs("R23", "R24", "R27")
def test_edge_r24_r27_a_private_unused_declaration_warns(pkg):
    files = {"mod": R.mapped("pub let shown = 1\nlet unused = 2")}
    res = pkg.Interpreter(files=files).run(R.mapped('import "mod"\nshown'))
    seen = [(d.code, d.file) for d in warnings(res)]
    assert ("UNUSED_VAR", "mod") in seen, seen


@pytest.mark.reqs("R26", "R27")
def test_edge_r26_r27_error_recovery_keeps_warnings(check):
    src = "let unused = 1\nlet a = = 1\nlet b = = 2"
    diags = check(src)
    assert [d.code for d in diags if d.severity == "error"] == ["SYNTAX", "SYNTAX"]
    assert any(d.code == "UNUSED_VAR" and d.severity == "warning" for d in diags)
    got = [(d.line, d.col) for d in diags]
    assert got == sorted(got), got


@pytest.mark.reqs("R25", "R26")
def test_edge_r26_r25_the_formatter_returns_an_erroring_source_unchanged(interp):
    src = R.mapped("let a = = 1\nlet b = = 2")
    assert interp.format_source(src) == src
    diags = interp.check(src)
    assert [d.code for d in diags if d.severity == "error"] == ["SYNTAX", "SYNTAX"]


@pytest.mark.reqs("R27", "R32")
def test_edge_r32_r27_a_failed_assertion_and_a_warning_coexist(run):
    src = 'let unused = 1\nassert false, "m"'
    res = run(src)
    codes = [d.code for d in res.diagnostics]
    assert "UNUSED_VAR" in codes and "ASSERT" in codes, codes
    got = [(d.line, d.col) for d in res.diagnostics]
    assert got == sorted(got), got


@pytest.mark.reqs("R27", "R29")
def test_edge_r29_r27_a_static_fold_error_and_a_warning_coexist(check):
    src = "let unused = 1\nlet x = 1 / 0\nx"
    diags = check(src)
    assert any(d.code == "UNUSED_VAR" and d.severity == "warning" for d in diags)
    assert [d.code for d in diags if d.severity == "error"] == ["DIV_ZERO"]
    got = [(d.line, d.col) for d in diags]
    assert got == sorted(got), got


@pytest.mark.reqs("R30", "R31")
def test_edge_r30_r31_a_host_function_receives_an_input(interp):
    interp.register_host("double", lambda v: v * 2, "(Int) -> Int")
    res = interp.run(R.mapped("double(n)"), inputs={"n": 21})
    ok(res, value=42, vtype=int)
