"""Boundary tests R07 (functions) -> R09 (exceptions)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src):
    return tally.Interpreter().run(src)


def test_stack_trace_format():
    res = run("const z = 0\nfun f() { 1 / z }\nfun g() { f() }\nprint(1)\ng()")
    assert res.value is None
    assert res.output == ["1"]
    [d] = res.diagnostics
    assert (d.code, d.line, d.col) == ("DIV_ZERO", 2, 13)
    assert "f@2:13 <- g@3:12 <- main@5:2" in d.message


def test_top_level_raise():
    [d] = run('raise "OOPS"').diagnostics
    assert (d.code, d.line, d.col) == ("OOPS", 1, 1)
    assert "main@1:1" in d.message


def test_rescue_runtime_error_inside_function():
    src = "const z = 0\nfun f() { 1 / z }\nattempt { f() } rescue e { e.code }"
    assert run(src).value == "DIV_ZERO"


def test_ret_passes_through_attempt():
    assert run("fun f() { attempt { ret 3 } rescue e { 4 }\n 5 }\nf()").value == 3


def test_limits_not_caught():
    res = run("fun f() { f() }\nattempt { f() } rescue e { 1 }")
    assert [d.code for d in res.diagnostics] == ["DEPTH_LIMIT"]


def test_bad_raise_code():
    assert run('attempt { raise "bad" } rescue e { e.code }').value == "TYPE_MISMATCH"
