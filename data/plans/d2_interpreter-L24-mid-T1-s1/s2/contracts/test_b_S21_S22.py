"""Boundary tests b_S21_S22: use/export <-> formatter."""
import knob


def fmt(src):
    return knob.Interpreter().format_source(src)


def same_behaviour(src, files=None):
    interp = knob.Interpreter(files=files)
    a = interp.run(src)
    b = interp.run(interp.format_source(src))
    assert (a.value, a.output, [d.code for d in a.diagnostics]) == (
        b.value, b.output, [d.code for d in b.diagnostics])


def test_export_and_use():
    assert fmt('export const a=1;use "lib"') == 'export const a = 1\nuse "lib"\n'


def test_behaviour_with_modules():
    files = {"lib": 'print("lib")\nexport const b = 2'}
    src = 'use "lib";export const a=b+1;a'
    assert knob.Interpreter(files=files).run(src).value == 3
    same_behaviour(src, files)
    out = fmt(src)
    assert fmt(out) == out
