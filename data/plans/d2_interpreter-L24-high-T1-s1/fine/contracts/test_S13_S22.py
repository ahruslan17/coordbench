"""Boundary tests S13 (functions) -> S22 (warnings)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def warnings(diags):
    return [d for d in diags if d.severity == "warning"]


def test_unreachable_after_return():
    res = run("fun f() {\nreturn 1\nprint(2)\n}\nf()")
    ws = warnings(res.diagnostics)
    assert [d.code for d in ws] == ["UNREACHABLE"]
    assert (ws[0].line, ws[0].col) == (3, 1)
    assert res.value == 1
    assert res.output == []


def test_read_inside_function_counts_as_use():
    res = run("let rate = 2\nfun f(x) { x * rate }\nf(3)")
    assert [d for d in res.diagnostics if d.code == "UNUSED_VAR"] == []
    assert res.value == 6


def test_unused_local_inside_function():
    res = run("fun f() {\n  let tmp = 1\n  2\n}\nf()")
    ws = warnings(res.diagnostics)
    assert [d.code for d in ws] == ["UNUSED_VAR"]
    assert (ws[0].line, ws[0].col) == (2, 7)


def test_warnings_precede_runtime_error():
    res = run("let unused = 1\nlet z = 0\n1 / z")
    assert [d.code for d in res.diagnostics] == ["UNUSED_VAR", "DIV_ZERO"]
    assert [d.severity for d in res.diagnostics] == ["warning", "error"]
