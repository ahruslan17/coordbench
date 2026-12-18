"""Boundary tests b_S10_S22: loop statements/comments <-> formatter."""
import knob


def fmt(src):
    return knob.Interpreter().format_source(src)


def same_behaviour(src, files=None):
    interp = knob.Interpreter(files=files)
    a = interp.run(src)
    b = interp.run(interp.format_source(src))
    assert (a.value, a.output, [d.code for d in a.diagnostics]) == (
        b.value, b.output, [d.code for d in b.diagnostics])


def test_while():
    assert fmt("var i=0\nwhile i<3 {i=i+1}") == "var i = 0\nwhile i < 3 {\n    i = i + 1\n}\n"


def test_for_with_nested_if_and_semicolons():
    src = "for x in [1,2] { if x==2 { break }; print(x) }"
    expected = "for x in [1, 2] {\n    if x == 2 {\n        break\n    }\n    print(x)\n}\n"
    assert fmt(src) == expected
    same_behaviour(src)


def test_comments_and_blank_lines():
    src = "# head\nvar a = 1 # tail\n\n\n# loop\nwhile false { continue }"
    expected = "# head\nvar a = 1 # tail\n\n# loop\nwhile false {\n    continue\n}\n"
    assert fmt(src) == expected
    assert fmt(expected) == expected


def test_if_else_from_spec():
    assert fmt("if true { 1 } else { 2 }") == "if true {\n    1\n} else {\n    2\n}\n"
