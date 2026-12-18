"""Boundary tests S07 (Functions) -> S13 (Warnings)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def warns(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "warning"]


def test_unreachable_after_ret():
    src = "fn f() { ret 1\nprint(2)\nprint(3) }\nf()"
    assert warns(tally.Interpreter().check(src)) == [("UNREACHABLE", 2, 1)]


def test_params_and_functions_not_unused():
    assert warns(tally.Interpreter().check("fn f(a, b) { 1 }")) == []


def test_read_inside_function_counts():
    assert warns(tally.Interpreter().check("let rate = 2\nfn g() { rate }")) == []


def test_unused_in_function_body():
    assert warns(tally.Interpreter().check("fn f() { let t = 1\n2 }\nf()")) == [("UNUSED_VAR", 1, 14)]


def test_warnings_do_not_block_run():
    r = tally.Interpreter().run("fn f() { ret 1\nprint(2) }\nf()")
    assert r.value == 1 and r.output == []
    assert [d.code for d in r.diagnostics] == ["UNREACHABLE"]
