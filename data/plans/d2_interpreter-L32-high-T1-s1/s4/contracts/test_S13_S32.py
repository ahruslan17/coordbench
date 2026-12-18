"""Boundary tests S13 -> S32 (switch layout)."""
import knob


def fmt(src):
    out = knob.Interpreter().format_source(src)
    assert knob.Interpreter().format_source(out) == out
    return out


def test_switch_arms_one_per_line():
    out = fmt("switch x { 1 => 10, _ => { 20 } }")
    assert out == "switch x {\n    1 => 10\n    _ => {\n        20\n    }\n}\n"


def test_patterns():
    out = fmt("switch r { {|a:1,b|} => b, [h,...t] => h, {|c,...|} => c, _ => 0 }")
    assert out == "switch r {\n    {| a: 1, b |} => b\n    [h, ...t] => h\n    {| c, ... |} => c\n    _ => 0\n}\n"


def test_behaviour_preserved():
    src = "let v = switch [1, 2] { [a, ...rest] => a + len(rest), _ => 0 }\nv"
    assert knob.Interpreter().run(fmt(src)).value == 2
