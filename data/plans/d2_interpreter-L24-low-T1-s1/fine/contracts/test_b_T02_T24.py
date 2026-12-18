"""Boundary tests b_T02_T24: comments survive formatting."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def fmt(src):
    return cellar.Interpreter().format_source(src)


def test_line_and_trailing_comments_kept():
    out = fmt("# head\nconst x=1 # tail\nx")
    assert out == "# head\nconst x = 1 # tail\nx\n"


def test_block_comment_kept_and_idempotent():
    src = "/* a /* nested */ b */\nconst y=2\ny"
    out = fmt(src)
    assert "/* a /* nested */ b */" in out
    assert fmt(out) == out


def test_syntax_error_returned_unchanged():
    for src in ["/* open", "const x = (", "\x00garbage"]:
        assert fmt(src) == src


def test_behaviour_preserved():
    src = "const a=1 /* c */ +2;print(a)"
    out = fmt(src)
    r1 = cellar.Interpreter().run(src)
    r2 = cellar.Interpreter().run(out)
    assert r1.output == r2.output == ["3"]
