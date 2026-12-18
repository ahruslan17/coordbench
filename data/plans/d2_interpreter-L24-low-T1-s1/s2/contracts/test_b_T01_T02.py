"""Boundary tests b_T01_T02: block comments on top of the core lexer."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_nested_block_comment_is_whitespace():
    res = cellar.Interpreter().run("const x = 1 /* a /* b */ c */ + 2\nx")
    assert res.value == 3


def test_multiline_comment_does_not_end_statement():
    res = cellar.Interpreter().run("const x = 1 + /* line\n more */ 2\nx")
    assert res.value == 3


def test_unterminated_block_comment_position():
    diags = cellar.Interpreter().check('const a = 1\n  /* open /* inner */ "x')
    errs = errors(diags)
    assert [d.code for d in errs] == ["SYNTAX"]
    assert (errs[0].line, errs[0].col) == (2, 3)


def test_division_still_works():
    assert cellar.Interpreter().run("10 / 2").value == 5


def test_never_raises_on_garbage():
    for src in ["/*", "/* /*", "*/", "\x00\xff/*"]:
        diags = cellar.Interpreter().check(src)
        assert all(isinstance(d.code, str) for d in diags)
