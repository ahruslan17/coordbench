"""Boundary tests S12 -> S26 (warnings in loops)."""
import knob


def warnings(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "warning"]


def test_unreachable_after_break():
    res = knob.Interpreter().run("while true {\nbreak\nprint(1)\n}")
    assert warnings(res.diagnostics) == [("UNREACHABLE", 3, 1)]
    assert res.output == []
    assert [d for d in res.diagnostics if d.severity == "error"] == []


def test_unused_in_loop_body_but_loop_var_exempt():
    assert warnings(knob.Interpreter().check("for x in [1] { let y = 1 }")) == [("UNUSED_VAR", 1, 20)]


def test_only_first_unreachable_statement():
    src = "var i = 0\nwhile i < 3 {\ni = i + 1\ncontinue\ni = 0\ni = 1\n}"
    assert warnings(knob.Interpreter().check(src)) == [("UNREACHABLE", 5, 1)]
