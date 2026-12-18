"""Boundary tests S08 (let/var) -> S11 (loops)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_while_with_break():
    res = run("var i = 0\nwhile true { i = i + 1\nif i == 4 { break } }\ni")
    assert errors(res.diagnostics) == []
    assert res.value == 4


def test_let_in_body_is_fresh_each_iteration():
    res = run("var i = 0\nwhile i < 3 { let t = i * 2\nprint(t)\ni = i + 1 }")
    assert errors(res.diagnostics) == []
    assert res.output == ["0", "2", "4"]


def test_break_outside_loop_is_syntax():
    errs = errors(tally.Interpreter().check("break"))
    assert [d.code for d in errs] == ["SYNTAX"]
    assert (errs[0].line, errs[0].col) == (1, 1)


def test_continue_outside_loop_is_syntax():
    errs = errors(tally.Interpreter().check("let a = 1\n  continue"))
    assert [d.code for d in errs] == ["SYNTAX"]
    assert (errs[0].line, errs[0].col) == (2, 3)


def test_assigning_let_inside_loop_is_immutable():
    errs = errors(tally.Interpreter().check("let n = 0\nwhile n < 1 { n = 1 }"))
    assert [d.code for d in errs] == ["IMMUTABLE"]
    assert (errs[0].line, errs[0].col) == (2, 15)


def test_overflow_inside_loop():
    res = run("var x = 4611686018427387904\nvar i = 0\nwhile i < 3 { x = x * 2\ni = i + 1 }")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["OVERFLOW"]
    assert (errs[0].line, errs[0].col) == (3, 21)
