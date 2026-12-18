"""Boundary tests S01 (core) -> S06 (Loops)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def check(src):
    return tally.Interpreter().check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_break_outside_loop():
    assert errs(check("break")) == [("SYNTAX", 1, 1)]
    assert errs(check("let a = 1\ncontinue\na")) == [("SYNTAX", 2, 1)]


def test_while_with_break():
    src = "let i = 0\nwhile true { i = i + 1\nif i == 4 { break } }\ni"
    assert run(src).value == 4


def test_loop_has_no_value():
    assert run("let i = 0\nwhile i < 1 { i = i + 1 }").value is None


def test_while_condition_type():
    r = run("while 1 { }")
    assert errs(r.diagnostics) in ([("TYPE_MISMATCH", 1, 7)],)


def test_step_limit():
    r = run("print(1)\nwhile true { }")
    assert errs(r.diagnostics)[0][0] == "STEP_LIMIT"
    assert r.output == ["1"] and r.value is None


def test_loop_is_not_expression():
    assert errs(check("let x = while true { }"))[0][0] == "SYNTAX"
