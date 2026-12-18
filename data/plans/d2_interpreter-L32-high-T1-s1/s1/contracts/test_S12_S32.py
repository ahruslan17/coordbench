"""Boundary tests S12 -> S32 (loop layout)."""
import knob


def fmt(src):
    out = knob.Interpreter().format_source(src)
    assert knob.Interpreter().format_source(out) == out
    return out


def test_while_with_semicolons():
    src = "var i=0;while i<3 {i=i+1;}\ni"
    out = fmt(src)
    assert out == "var i = 0\nwhile i < 3 {\n    i = i + 1\n}\ni\n"
    assert knob.Interpreter().run(out).value == 3


def test_nested_for_if_break():
    assert fmt("for x in [1] { if x>0 {break} }") == "for x in [1] {\n    if x > 0 {\n        break\n    }\n}\n"
