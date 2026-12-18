"""Boundary tests S01 -> S25 (error recovery)."""
import knob


def check(src):
    return [(d.code, d.line, d.col) for d in knob.Interpreter().check(src) if d.severity == "error"]


def test_two_errors_on_two_lines():
    assert check("let a = = 1\nlet b = = 2") == [("SYNTAX", 1, 9), ("SYNTAX", 2, 9)]


def test_cap_of_three():
    src = "let = 1\nlet b = = 2\nlet c = )\nlet d = = 4"
    assert check(src) == [("SYNTAX", 1, 5), ("SYNTAX", 2, 9), ("SYNTAX", 3, 9)]


def test_semicolon_is_a_boundary():
    assert check("let a = = 1; let b = 2; let c = = 3") == [("SYNTAX", 1, 9), ("SYNTAX", 1, 33)]


def test_only_syntax_errors_reported():
    assert check("let a = = 1\nundefined_name") == [("SYNTAX", 1, 9)]
    res = knob.Interpreter().run("print(1)\nlet a = = 1")
    assert res.output == [] and res.value is None


def test_deep_nesting_does_not_crash():
    diags = knob.Interpreter().check("(" * 5000 + "1" + ")" * 5000)
    assert [(d.code, d.line, d.col) for d in diags] == [("DEPTH_LIMIT", 1, 1001)]
