"""Boundary tests S05 -> S32 (operator spacing and parentheses)."""
import knob


def fmt(src):
    out = knob.Interpreter().format_source(src)
    assert knob.Interpreter().format_source(out) == out
    return out


def test_keyword_operators_and_parens():
    assert fmt("let b=not true and(false or true)") == "let b = not true and (false or true)\n"


def test_unary_minus_and_coalesce():
    assert fmt("let c=-1") == "let c = -1\n"
    assert fmt("let n=nil??1") == "let n = nil ?? 1\n"


def test_behaviour_preserved():
    src = "let a=(1+2)*3\nlet b=-a%4\nb"
    out = fmt(src)
    assert out == "let a = (1 + 2) * 3\nlet b = -a % 4\nb\n"
    assert knob.Interpreter().run(out).value == knob.Interpreter().run(src).value
