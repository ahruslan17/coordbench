"""Boundary tests R01 (core) -> R03 (interpolation)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_basic_interpolation_uses_top_level_form():
    assert tally.Interpreter().run('const n = 2\n"n=${n + 1}"').value == "n=3"
    assert tally.Interpreter().run('"${"x" + "y"}!"').value == "xy!"


def test_literal_dollar():
    assert tally.Interpreter().run('"a$b"').value == "a$b"
    assert tally.Interpreter().run('"\\${x}"').value == "${x}"


def test_positions_inside_interpolation_are_original():
    assert errs(tally.Interpreter().check('"${y}"')) == [("UNDEFINED", 1, 4)]
    assert errs(tally.Interpreter().check('\n  "ab${zz}"')) == [("UNDEFINED", 2, 8)]


def test_unterminated_string_wins_over_unterminated_interp():
    assert errs(tally.Interpreter().check('"abc ${')) == [("SYNTAX", 1, 1)]


def test_no_value_inside_interpolation():
    res = tally.Interpreter().run('"${print()}"')
    assert [d.code for d in res.diagnostics] == ["NO_VALUE"]
    assert (res.diagnostics[0].line, res.diagnostics[0].col) == (1, 4)
