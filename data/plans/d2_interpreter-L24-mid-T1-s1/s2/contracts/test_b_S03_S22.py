"""Boundary tests b_S03_S22: string literals/interpolation <-> formatter."""
import knob


def fmt(src):
    return knob.Interpreter().format_source(src)


def same_behaviour(src, files=None):
    interp = knob.Interpreter(files=files)
    a = interp.run(src)
    b = interp.run(interp.format_source(src))
    assert (a.value, a.output, [d.code for d in a.diagnostics]) == (
        b.value, b.output, [d.code for d in b.diagnostics])


def test_interpolation_kept_verbatim():
    assert fmt('const s="a${1+2}b"') == 'const s = "a${1+2}b"\n'


def test_escapes_kept_verbatim():
    assert fmt('print("a\\tb")') == 'print("a\\tb")\n'


def test_syntax_error_returned_unchanged():
    assert fmt('"abc ${x') == '"abc ${x'
    assert fmt('const s = "a${b"') == 'const s = "a${b"'


def test_idempotent_and_same_behaviour():
    src = 'const n=2;print("n=${n+1}","\\$")'
    once = fmt(src)
    assert fmt(once) == once
    same_behaviour(src)
