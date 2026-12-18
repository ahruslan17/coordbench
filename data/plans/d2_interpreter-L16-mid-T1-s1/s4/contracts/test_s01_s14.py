"""Boundary tests s01_core_strings -> s14_error_recovery."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import cellar  # noqa: E402


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def check(src):
    return errs(cellar.Interpreter().check(src))


def test_two_errors_each_at_own_position():
    assert check("let a = = 1\nlet b = = 2") == [("SYNTAX", 1, 9), ("SYNTAX", 2, 9)]


def test_semicolon_is_boundary():
    assert check("let a = = 1; let b = = 2") == [("SYNTAX", 1, 9), ("SYNTAX", 1, 22)]


def test_cap_at_five():
    src = "\n".join(f"let a{i} = = {i}" for i in range(7))
    diags = check(src)
    assert len(diags) == 5
    assert [d[1] for d in diags] == [1, 2, 3, 4, 5]


def test_lexer_errors_counted_and_ordered():
    diags = check('let s = "abc\nlet t = = 1')
    assert diags == [("SYNTAX", 1, 9), ("SYNTAX", 2, 9)]


def test_no_semantic_errors_when_syntax_errors():
    assert check("let a = = 1\nundefined_name") == [("SYNTAX", 1, 9)]


def test_garbage_never_raises():
    for src in ["\x00\x01\xff", "@@@@\n####\n$$$$", ")))(((", "}" * 50, "let let " * 500]:
        diags = cellar.Interpreter().check(src)
        assert 1 <= len([d for d in diags if d.code == "SYNTAX"]) <= 5


def test_run_does_not_execute():
    res = cellar.Interpreter().run('print("x")\nlet a = = 1')
    assert res.output == [] and res.value is None
