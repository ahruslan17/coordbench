"""Boundary tests S13 -> S15 (pattern bindings and shadowing)."""
import knob


def check(src):
    return [(d.code, d.line, d.col) for d in knob.Interpreter().check(src) if d.severity == "error"]


def test_pattern_binding_shadows_outer_name():
    assert check("let n = 1\nswitch 2 { n => n }") == [("SHADOWED", 2, 12)]


def test_later_declaration_does_not_shadow():
    assert check("switch 2 { n => n }\nlet n = 1") == []
