"""Boundary tests S01 (core lexer) -> S03 (block comments)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_nested_comment_is_one_comment():
    res = run("/* a /* b */ c */ 1")
    assert errors(res.diagnostics) == []
    assert res.value == 1


def test_unterminated_comment_is_syntax_at_opener():
    diags = tally.Interpreter().check("let x = 1\nx /* open")
    errs = errors(diags)
    assert [d.code for d in errs] == ["SYNTAX"]
    assert (errs[0].line, errs[0].col) == (2, 3)


def test_unterminated_nested_comment_reports_outermost():
    diags = tally.Interpreter().check("1 /* a /* b */")
    errs = errors(diags)
    assert [d.code for d in errs] == ["SYNTAX"]
    assert (errs[0].line, errs[0].col) == (1, 3)


def test_comment_marker_inside_string_is_text():
    assert run('"/* not a comment */"').value == "/* not a comment */"


def test_line_comment_and_block_comment_coexist():
    res = run("let x = 4 # /* ignored\nx")
    assert errors(res.diagnostics) == []
    assert res.value == 4


def test_garbage_comments_never_raise():
    for src in ["/*/", "/**/", "/*" * 3000, "*/", "/* \x00 */ 1"]:
        res = run(src)
        assert isinstance(res.diagnostics, list)
