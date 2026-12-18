"""Global rules G1-G5 (only the selected ones run)."""
import pytest

from oracle import R, err, errors, ok, points

GARBAGE = [
    "", " ", "\n\n", "\t\r\n", "\x00\x01\x02", "\ufeff", "let", "let x =", "1 +", "+ 1", "}", "{{",
    "((((", "))))", "1 2 3", "if", "if true", "if true {", "{", "#", "let x = 1\n\x00",
    "92233720368547758089999", "let 1 = 2", "@@", "1;", "true false", "let x = 1 // 2",
    "let x = \"abc", "/*", "*/", "x = ", "let x = if { }", "\u2028 x", "print(",
]


def _check_diagnostic_shape(res):
    """Every diagnostic is a total, closed-list answer: code, file, 1-based line/col, severity."""
    allowed = R.codes()
    for d in res.diagnostics:
        assert d.code in allowed, f"code {d.code!r} not announced by the spec"
        assert isinstance(d.file, str) and d.file
        assert isinstance(d.line, int) and d.line >= 1
        assert isinstance(d.col, int) and d.col >= 1
        assert d.severity in ("error", "warning")
        assert isinstance(d.message, str)


# ---------------------------------------------------------------- G1 diagnostics are total

@pytest.mark.inv("G1")
def test_g1_garbage_never_raises(run):
    for src in GARBAGE:
        res = run(src)
        assert isinstance(res.output, list) and all(isinstance(x, str) for x in res.output)
        assert res.value is None or isinstance(res.value, (int, bool))
        _check_diagnostic_shape(res)


@pytest.mark.inv("G1")
def test_g1_check_never_raises(check):
    for src in GARBAGE:
        diags = check(src)
        assert isinstance(diags, list)
        for d in diags:
            assert d.code in R.codes()
            assert d.line >= 1 and d.col >= 1


@pytest.mark.inv("G1")
def test_g1_unterminated_string_is_syntax(run):
    res = run('let x = "abc')
    err(res, "SYNTAX")
    assert res.value is None


@pytest.mark.inv("G1")
@pytest.mark.reqs("R03")
def test_g1_unterminated_block_comment_is_syntax(run):
    src = "let x = 1 /* never closed\nx"
    err(run(src), "SYNTAX", src, "/*")


@pytest.mark.inv("G1")
def test_g1_very_long_line_never_raises(run):
    src = "1" + " + 1" * 2000
    res = run(src)
    _check_diagnostic_shape(res)
    if not errors(res):
        assert res.value == 2001


# ---------------------------------------------------------------- G2 determinism

def _signature(res):
    return (res.value, list(res.output), [(d.code, d.severity, d.line, d.col) for d in res.diagnostics])


@pytest.mark.inv("G2")
def test_g2_same_call_same_result_on_one_interpreter(run):
    src = "let x = 1\nprint(x + 1)\nlet z = 0\n10 / z"
    assert _signature(run(src)) == _signature(run(src))


@pytest.mark.inv("G2")
def test_g2_fresh_interpreters_agree(pkg):
    src = R.mapped("let x = 1\nprint(x + 1)\nx + 2")
    a = pkg.Interpreter().run(src)
    b = pkg.Interpreter().run(src)
    assert _signature(a) == _signature(b)
    assert a.value == 3 and a.output == ["2"]


@pytest.mark.inv("G2")
def test_g2_diagnostics_sorted_by_position(run):
    src = "let x = a + b"
    res = run(src)
    err(res, "UNDEFINED", src, "a")
    got = [(d.line, d.col) for d in errors(res)]
    assert got == sorted(got), f"diagnostics not sorted: {got}"
    assert len(got) == 2, f"both undefined names reported: {points(res)}"


@pytest.mark.inv("G2")
def test_g2_runtime_error_deterministic_across_interpreters(pkg):
    src = R.mapped("print(1)\nlet z = 0\n10 / z")
    a = pkg.Interpreter().run(src)
    b = pkg.Interpreter().run(src)
    assert _signature(a) == _signature(b)
    assert a.output == ["1"] and errors(a)[0].code == "DIV_ZERO"


# ---------------------------------------------------------------- G3 integer semantics

MAX_SRC = "let m = 9223372036854775807"
MIN_SRC = "let a = 9223372036854775807\nlet m = -a - 1"


@pytest.mark.inv("G3")
def test_g3_addition_overflow(run):
    src = MAX_SRC + "\nm + 1"
    d = err(run(src), "OVERFLOW", src, "+")
    assert d.code == "OVERFLOW"
    # no wrap-around: the value is not MIN
    assert run(src).value is None


@pytest.mark.inv("G3")
def test_g3_subtraction_and_unary_minus_overflow(run):
    src = MIN_SRC + "\nm - 1"
    err(run(src), "OVERFLOW", src, "-", 2)
    src = MIN_SRC + "\n-m"
    err(run(src), "OVERFLOW", src, "-m")


@pytest.mark.inv("G3")
def test_g3_multiplication_overflow(run):
    src = MAX_SRC + "\nm * 2"
    err(run(src), "OVERFLOW", src, "*")


@pytest.mark.inv("G3")
def test_g3_division_overflow(run):
    src = MIN_SRC + "\nm / -1"
    err(run(src), "OVERFLOW", src, "/")
    # `MIN % -1` is 0, not an overflow (the exact remainder is representable)
    ok(run(MIN_SRC + "\nm % -1"), value=0)


@pytest.mark.inv("G3")
def test_g3_literal_out_of_range_is_static(run, check):
    src = "9223372036854775808"
    res = run(src)
    err(res, "OVERFLOW", src, "9223372036854775808")
    assert res.value is None and res.output == []
    assert [d.code for d in check(src) if d.severity == "error"] == ["OVERFLOW"]


# ---------------------------------------------------------------- G4 evaluation order

@pytest.mark.inv("G4")
def test_g4_statements_run_in_order(run):
    ok(run("print(1)\nprint(2)\nprint(3)"), output=["1", "2", "3"])


@pytest.mark.inv("G4")
def test_g4_error_in_the_left_operand_prevents_the_right(run):
    res = run("let z = 0\n(1 / z) + print(2)")
    err(res, "DIV_ZERO")
    assert res.output == []


@pytest.mark.inv("G4")
def test_g4_error_in_the_first_call_argument_prevents_later_arguments(run):
    res = run("print(print(1), print(2))")
    err(res, "NO_VALUE")
    assert res.output == ["1"]


@pytest.mark.inv("G4")
@pytest.mark.reqs("R05")
def test_g4_short_circuit_skips_the_right_operand(run):
    ok(run("let z = 0\nfalse and (1 / z == 1)"), value=False)
    ok(run("let z = 0\ntrue or (1 / z == 1)"), value=True)


@pytest.mark.inv("G4")
@pytest.mark.reqs("R06")
def test_g4_error_in_the_first_list_element_prevents_later_elements(run):
    res = run("let z = 0\n[1 / z, print(2)]")
    err(res, "DIV_ZERO")
    assert res.output == []


# ---------------------------------------------------------------- G5 resource limits

@pytest.mark.inv("G5")
def test_g5_deeply_nested_parentheses_work(run):
    depth = 500
    src = "(" * depth + "1" + ")" * depth
    ok(run(src), value=1)


@pytest.mark.inv("G5")
def test_g5_very_deep_nesting_never_crashes(run):
    depth = 20000
    src = "(" * depth + "1" + ")" * depth
    res = run(src)
    _check_diagnostic_shape(res)
    assert res.value in (None, 1)


@pytest.mark.inv("G5")
@pytest.mark.reqs("R11")
def test_g5_step_limit_stops_an_infinite_loop(run):
    src = f"{R.mut} i = 0\nwhile true {{\n  i = i + 1\n}}"
    res = run(src)
    err(res, "STEP_LIMIT")
    assert res.value is None


@pytest.mark.inv("G5")
@pytest.mark.reqs("R13")
def test_g5_deep_recursion_hits_the_depth_limit(run):
    src = "fn f(n) {\n  f(n + 1)\n}\nf(0)"
    err(run(src), "DEPTH_LIMIT")
