"""Boundary tests b_S18_S22: date/number literal texts <-> formatter."""
import knob


def fmt(src):
    return knob.Interpreter().format_source(src)


def same_behaviour(src, files=None):
    interp = knob.Interpreter(files=files)
    a = interp.run(src)
    b = interp.run(interp.format_source(src))
    assert (a.value, a.output, [d.code for d in a.diagnostics]) == (
        b.value, b.output, [d.code for d in b.diagnostics])


def test_date_literal_and_call():
    src = "const d=@2024-03-01\nadd_days(d,1)"
    assert fmt(src) == "const d = @2024-03-01\nadd_days(d, 1)\n"
    same_behaviour(src)


def test_literal_texts_kept():
    assert fmt("print(1_000,12.50)") == "print(1_000, 12.50)\n"


def test_else_if_chain():
    src = "const d=@2024-03-01\nif d<@2025-01-01 {1} else if true {2} else {3}"
    expected = (
        "const d = @2024-03-01\n"
        "if d < @2025-01-01 {\n    1\n} else if true {\n    2\n} else {\n    3\n}\n"
    )
    assert fmt(src) == expected
    assert fmt(expected) == expected
    same_behaviour(src)
