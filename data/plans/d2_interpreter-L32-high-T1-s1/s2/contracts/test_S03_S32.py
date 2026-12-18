"""Boundary tests S03 -> S32 (comments and layout in the formatter)."""
import knob


def fmt(src):
    out = knob.Interpreter().format_source(src)
    assert knob.Interpreter().format_source(out) == out
    return out


def test_line_comments_kept():
    assert fmt("# head\nlet x=1 # tail") == "# head\nlet x = 1 # tail\n"


def test_block_comment_line_kept():
    assert fmt("/* c */\nlet y=2") == "/* c */\nlet y = 2\n"


def test_blank_lines_collapsed():
    assert fmt("let a = 1\n\n\n\nlet b = 2") == "let a = 1\n\nlet b = 2\n"


def test_comment_inside_block():
    assert fmt("if true {\n# inside\n1\n}") == "if true {\n    # inside\n    1\n}\n"


def test_syntax_errors_unchanged():
    assert knob.Interpreter().format_source("let = 1") == "let = 1"
    assert knob.Interpreter().format_source("let a = 1 /* x") == "let a = 1 /* x"
