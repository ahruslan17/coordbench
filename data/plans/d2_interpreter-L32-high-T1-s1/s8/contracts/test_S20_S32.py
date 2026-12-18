"""Boundary tests S20 -> S32 (literal text in the formatter)."""
import knob


def fmt(src):
    out = knob.Interpreter().format_source(src)
    assert knob.Interpreter().format_source(out) == out
    return out


def test_date_literal():
    assert fmt("let d=@2024-03-01") == "let d = @2024-03-01\n"


def test_number_literals_verbatim():
    src = "let n=1_000+2.50\nn"
    out = fmt(src)
    assert out == "let n = 1_000 + 2.50\nn\n"
    assert knob.Interpreter().run(out).value == knob.Interpreter().run(src).value
