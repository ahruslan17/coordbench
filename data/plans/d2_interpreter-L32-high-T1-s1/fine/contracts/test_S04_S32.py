"""Boundary tests S04 -> S32 (string literals in the formatter)."""
import knob


def fmt(src):
    out = knob.Interpreter().format_source(src)
    assert knob.Interpreter().format_source(out) == out
    return out


def test_string_literal_verbatim():
    src = 'let s="a${1+2}\\n"\ns'
    out = fmt(src)
    assert out == 'let s = "a${1+2}\\n"\ns\n'
    assert knob.Interpreter().run(out).value == knob.Interpreter().run(src).value


def test_call_spacing():
    assert fmt('print( "x" ,"y" )') == 'print("x", "y")\n'
