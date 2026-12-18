"""Boundary tests b_T05_T24: strings are emitted verbatim by the formatter."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def fmt(src):
    return cellar.Interpreter().format_source(src)


def test_interpolation_verbatim():
    src = 'const n=2\nprint("n=${n+1}  \\t\\$x")'
    out = fmt(src)
    assert out == 'const n = 2\nprint("n=${n+1}  \\t\\$x")\n'


def test_nested_interpolation_idempotent_and_same_output():
    src = 'const s="v";print("${"a" + "${s}"}!")'
    out = fmt(src)
    assert fmt(out) == out
    assert cellar.Interpreter().run(src).output == cellar.Interpreter().run(out).output == ["av!"]


def test_unterminated_interpolation_unchanged():
    src = 'print("${1 + ")'
    assert fmt(src) == src
