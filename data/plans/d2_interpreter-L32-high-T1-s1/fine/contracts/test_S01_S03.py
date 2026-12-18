"""Boundary tests S01 -> S03 (block comments in the lexer)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def codes(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_nested_block_comment():
    assert run("let x = 1 /* a /* b */ c */ + 2\nx").value == 3


def test_unterminated_block_comment_position():
    diags = knob.Interpreter().check("let x = 1\n  /* never closed")
    assert codes(diags) == [("SYNTAX", 2, 3)]


def test_markers_inside_strings_are_text():
    assert run('"/* not */ # either"').value == "/* not */ # either"


def test_multiline_comment_keeps_positions():
    diags = knob.Interpreter().check("/* a\nb */ zz")
    assert codes(diags) == [("UNDEFINED", 2, 6)]


def test_comments_are_collected_for_formatter():
    from knob.lexer import tokenize

    found = []
    tokenize("1 /* c */ # d", comments=found)
    assert [t.kind for t in found] == ["COMMENT", "COMMENT"]
    assert found[0].text == "/* c */"
    assert (found[0].line, found[0].col) == (1, 3)
