"""Boundary tests b_S24_S22: assert/logical operators <-> formatter."""
import knob


def fmt(src):
    return knob.Interpreter().format_source(src)


def same_behaviour(src, files=None):
    interp = knob.Interpreter(files=files)
    a = interp.run(src)
    b = interp.run(interp.format_source(src))
    assert (a.value, a.output, [(d.code, d.message) for d in a.diagnostics]) == (
        b.value, b.output, [(d.code, d.message) for d in b.diagnostics])


def test_assert_layout():
    assert fmt('assert 1<2,"ok"') == 'assert 1 < 2, "ok"\n'


def test_logical_layout():
    src = 'const ok=not false and 1<2;assert ok,"m"'
    assert fmt(src) == 'const ok = not false and 1 < 2\nassert ok, "m"\n'


def test_failing_assert_behaviour_preserved():
    src = 'print("a");assert 1>2 or false,"boom"'
    same_behaviour(src)
    out = fmt(src)
    assert fmt(out) == out
