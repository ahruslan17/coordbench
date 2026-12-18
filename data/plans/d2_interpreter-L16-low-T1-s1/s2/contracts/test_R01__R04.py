"""Boundary tests R01 (core) -> R04 (lists)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src):
    return tally.Interpreter().run(src)


def errs(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_literal_len_slice():
    assert run("[1, 2, 3]").value == [1, 2, 3]
    assert run("len([1, 2, 3])").value == 3
    assert run("[10, 20, 30, 40][1:3]").value == [20, 30]
    assert run("[1, 2, 3][5:9]").value == []
    assert run("[1, 2, 3][:2]").value == [1, 2]


def test_index_errors_at_bracket():
    assert errs(run("[1, 2][2]")) == [("INDEX", 1, 7)]
    assert errs(run("[1, 2, 3][-1]"))[0][0] == "INDEX"


def test_push_and_concat_are_pure():
    assert run("const a = [1]\nconst b = push(a, 2)\n[a, b]").value == [[1], [1, 2]]
    assert run("[1] + [2]").value == [1, 2]


def test_nested_printing_uses_format_nested():
    assert run('print([1, "a\\n"])').output == ['[1, "a\\n"]']


def test_builtin_arity_at_paren():
    assert errs(run("push([1])")) == [("ARITY", 1, 5)]
