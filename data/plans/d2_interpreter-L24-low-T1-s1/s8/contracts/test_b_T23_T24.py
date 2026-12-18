"""Boundary tests b_T23_T24: formatting assert statements."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def fmt(src):
    return cellar.Interpreter().format_source(src)


def test_assert_spacing():
    assert fmt('assert 1<2,"ok";assert false , "boom"') == 'assert 1 < 2, "ok"\nassert false, "boom"\n'


def test_assert_behaviour_preserved():
    src = 'assert 1>2,"m";print(1)'
    out = fmt(src)
    a = cellar.Interpreter().run(src)
    b = cellar.Interpreter().run(out)
    assert [(d.code, d.message) for d in a.diagnostics] == [(d.code, d.message) for d in b.diagnostics] == [("ASSERT", "m")]
    assert a.output == b.output == ["1"]
