"""Boundary tests s05_s07: dict schema entries -> allowed values."""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    def now(self):
        return self._now


def run(steps, inputs, clock=None, state=None):
    return sensorium.Pipeline({"steps": steps}, clock or Clock(), state).run(inputs)


def validate_entry(entry):
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"s": entry}}]
    return [(i.code, i.step) for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def test_first_matching_spelling():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv",
              "schema": {"s": {"type": "str", "allowed": ["Gold", "gold"], "ignore_case": True}}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.csv": "s\nGOLD\ngold\n"})
    assert res.outputs["out.csv"] == "s\nGold\nGold\n"


def test_invalid_combinations_are_bad_step():
    assert validate_entry({"type": "str", "allowed": ["a"]}) == []
    assert validate_entry({"type": "str", "allowed": []}) == [("BAD_STEP", "r")]
    assert validate_entry({"type": "str", "ignore_case": True}) == [("BAD_STEP", "r")]
    assert validate_entry({"type": "decimal", "decimal_sep": ",", "allowed": ["1,5"]}) == [("BAD_STEP", "r")]
