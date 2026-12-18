"""Boundary tests s13_s23: scd2 -> explain()."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class ExplodingClock:
    def now(self):
        raise AssertionError("explain() must not read the clock")


def test_scd2_inputs_and_columns():
    steps = [
        {"id": "s", "op": "read_csv", "path": "src.csv", "schema": {"plan": "str", "id": "int", "extra": "str"}},
        {"id": "cur", "op": "read_csv", "path": "dim.csv",
         "schema": {"id": "int", "plan": "str", "valid_from": "timestamp", "valid_to": "timestamp"}},
        {"id": "d", "op": "scd2", "input": "s", "current": "cur", "key": ["id"], "tracked": ["plan"]},
    ]
    plan = sensorium.Pipeline({"steps": steps}, ExplodingClock()).explain()
    assert list(plan[2].inputs) == ["s", "cur"]
    assert list(plan[2].columns) == [
        ("id", "int"), ("plan", "str"), ("valid_from", "timestamp"), ("valid_to", "timestamp")]
