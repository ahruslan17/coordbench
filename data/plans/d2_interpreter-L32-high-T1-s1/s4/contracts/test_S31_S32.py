"""Boundary tests S31 -> S32 (ensure/try/if layout, robustness)."""
import knob


def fmt(src):
    out = knob.Interpreter().format_source(src)
    assert knob.Interpreter().format_source(out) == out
    return out


def test_ensure():
    assert fmt('ensure x>1,"m"') == 'ensure x > 1, "m"\n'


def test_try_catch():
    assert fmt('try{throw "E"}catch e{0}') == 'try {\n    throw "E"\n} catch e {\n    0\n}\n'


def test_else_if_chain_in_expression():
    out = fmt("let x=if a {1} else if b {2} else {3}")
    assert out == "let x = if a {\n    1\n} else if b {\n    2\n} else {\n    3\n}\n"


def test_behaviour_preserved_on_program():
    src = 'var t=0;for i in [1,2,3]{t=t+i}\nensure t==6,"sum"\nprint(t);t'
    out = fmt(src)
    a, b = knob.Interpreter().run(src), knob.Interpreter().run(out)
    assert (a.value, a.output) == (b.value, b.output) == (6, ["6"])


def test_deep_nesting_returned_unchanged():
    src = "(" * 5000 + "1" + ")" * 5000
    assert knob.Interpreter().format_source(src) == src
