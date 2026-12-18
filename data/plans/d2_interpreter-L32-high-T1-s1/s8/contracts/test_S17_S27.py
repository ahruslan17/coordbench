"""Boundary tests S17 -> S27 (tracing)."""
import knob


def trace(src):
    return knob.Interpreter().run(src, trace=True)


def test_error_ended_call_has_no_return_line():
    res = trace("fun f(x) { 1 / x }\ntry { f(0) } catch e { 0 }")
    assert res.trace == ["call f(0)"]
    assert res.value == 0


def test_lambda_and_no_value():
    assert trace("let g = |x| x\ng(1)").trace == ["call <fn>(1)", "return <fn> -> 1"]
    assert trace("fun p() { print(1) }\np()").trace == ["call p()", "return p"]


def test_printed_forms_and_defaults():
    assert trace('fun id(s) { s }\nid("a")').trace == ["call id(a)", "return id -> a"]
    assert trace("fun inc(x, d = 1) { x + d }\ninc(4)").trace == ["call inc(4, 1)", "return inc -> 5"]


def test_nested_and_callbacks():
    assert trace("fun a(x) { x }\nfun b(x) { a(x) + 1 }\nb(1)").trace == [
        "call b(1)", "call a(1)", "return a -> 1", "return b -> 2"]
    assert trace("map([1], |x| x + 1)").trace == ["call <fn>(1)", "return <fn> -> 2"]


def test_trace_kept_on_uncaught_error():
    res = trace("fun f(x) { 1 / x }\nf(0)")
    assert res.trace == ["call f(0)"]
    assert [d.code for d in res.diagnostics if d.severity == "error"] == ["DIV_ZERO"]
