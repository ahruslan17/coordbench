"""Boundary tests S24 -> S32 (import/export in the formatter)."""
import knob


def fmt(src):
    out = knob.Interpreter().format_source(src)
    assert knob.Interpreter().format_source(out) == out
    return out


def test_import_and_export_fun():
    out = fmt('import "lib"\nexport fun f(a,b=1){a+b}')
    assert out == 'import "lib"\nexport fun f(a, b = 1) {\n    a + b\n}\n'


def test_export_let():
    assert fmt("export   let x=1") == "export let x = 1\n"
