"""Boundary tests R05 (records) -> R09 (exceptions)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src):
    return tally.Interpreter().run(src)


def test_error_record_fields():
    assert run('attempt { raise "E" } rescue e { e.code }').value == "E"
    assert run('attempt { "a"[5] } rescue e { e.line * 100 + e.col }').value == 114


def test_error_record_shape():
    assert run('attempt { raise "E" } rescue e { e }').value == {"code": "E", "line": 1, "col": 11}


def test_error_record_printing():
    assert run('attempt { raise "E" } rescue e { print(e) }').output == ['{code: "E", line: 1, col: 11}']
