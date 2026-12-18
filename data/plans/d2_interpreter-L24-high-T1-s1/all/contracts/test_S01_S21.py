"""Boundary tests S01 (core parser) -> S21 (error recovery)."""
import tally


def check(src):
    return tally.Interpreter().check(src)


def test_two_errors_each_at_own_position():
    diags = check("let a = = 1\nlet b = = 2")
    assert [d.code for d in diags] == ["SYNTAX", "SYNTAX"]
    assert [(d.line, d.col) for d in diags] == [(1, 9), (2, 9)]


def test_at_most_three():
    src = "\n".join("let a%d = = %d" % (i, i) for i in range(5))
    diags = [d for d in check(src) if d.severity == "error"]
    assert [d.code for d in diags] == ["SYNTAX"] * 3
    assert [(d.line, d.col) for d in diags] == [(1, 10), (2, 10), (3, 10)]


def test_semicolon_is_a_boundary():
    diags = check("let a = = 1; let b = = 2")
    assert [(d.line, d.col) for d in diags] == [(1, 9), (1, 22)]


def test_program_with_syntax_errors_is_not_run():
    res = tally.Interpreter().run('print("x")\nlet = 2')
    assert res.output == []
    assert res.value is None
    assert [d.code for d in res.diagnostics] == ["SYNTAX"]


def test_garbage_never_raises():
    for src in ["@@@\n###\n$$$", ")))\n]]]\n}}}", "let\nlet\nlet\nlet", "\x00\x01\x02", "(" * 5000]:
        diags = check(src)
        assert all(d.code in ("SYNTAX", "DEPTH_LIMIT") for d in diags if d.severity == "error")
        assert len([d for d in diags if d.code == "SYNTAX"]) <= 3
