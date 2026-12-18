"""Boundary tests b_S11_S22: switch/patterns <-> formatter."""
import knob


def fmt(src):
    return knob.Interpreter().format_source(src)


def same_behaviour(src, files=None):
    interp = knob.Interpreter(files=files)
    a = interp.run(src)
    b = interp.run(interp.format_source(src))
    assert (a.value, a.output, [d.code for d in a.diagnostics]) == (
        b.value, b.output, [d.code for d in b.diagnostics])


SRC = "const x = 1\nswitch x { 1 => 10, [a, ...r] => a, {| a: p, b |} => p, _ => { 20 } }"
EXPECTED = (
    "const x = 1\n"
    "switch x {\n"
    "    1 => 10\n"
    "    [a, ...r] => a\n"
    "    {| a: p, b |} => p\n"
    "    _ => {\n"
    "        20\n"
    "    }\n"
    "}\n"
)


def test_switch_layout():
    assert fmt(SRC) == EXPECTED


def test_switch_idempotent_and_behaviour():
    assert fmt(EXPECTED) == EXPECTED
    same_behaviour(SRC)
    assert knob.Interpreter().run(EXPECTED).value == 10


def test_non_exhaustive_preserved():
    src = "switch 2 {1=>3,2=>4}"
    assert fmt(src) == "switch 2 {\n    1 => 3\n    2 => 4\n}\n"
    same_behaviour(src)
