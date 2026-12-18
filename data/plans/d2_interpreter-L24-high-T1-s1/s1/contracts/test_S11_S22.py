"""Boundary tests S11 (loops) -> S22 (warnings)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def warnings(diags):
    return [d for d in diags if d.severity == "warning"]


def test_unreachable_after_break():
    res = run("var i = 0\nwhile i < 3 {\ni = i + 1\nbreak\ni = 5\n}\ni")
    assert [d for d in res.diagnostics if d.severity == "error"] == []
    ws = warnings(res.diagnostics)
    assert [d.code for d in ws] == ["UNREACHABLE"]
    assert (ws[0].line, ws[0].col) == (5, 1)
    assert res.value == 1


def test_only_first_statement_after_continue():
    res = run("for x in [1] {\nprint(x)\ncontinue\nprint(2)\nprint(3)\n}")
    ws = [d for d in warnings(res.diagnostics) if d.code == "UNREACHABLE"]
    assert len(ws) == 1
    assert (ws[0].line, ws[0].col) == (4, 1)
    assert res.output == ["1"]


def test_loop_variable_not_reported():
    res = run("var n = 0\nfor x in [1, 2] { n = n + 1 }\nn")
    assert [d for d in res.diagnostics if d.code == "UNUSED_VAR"] == []
    assert res.value == 2


def test_assigned_but_never_read_var_reported():
    res = run("var x = 1\nx = 2")
    ws = warnings(res.diagnostics)
    assert [d.code for d in ws] == ["UNUSED_VAR"]
    assert (ws[0].line, ws[0].col) == (1, 5)
