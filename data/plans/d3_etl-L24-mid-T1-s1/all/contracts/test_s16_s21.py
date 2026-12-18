"""Boundary tests s16_s21: CSV output options -> merge writer."""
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


STEPS = [
    {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "x": "decimal"}},
    {"id": "w", "op": "write_csv", "path": "out.csv", "mode": "merge", "key": ["id"],
     "delimiter": ";", "decimal_sep": ",", "null": "NULL"},
]


def test_existing_file_read_with_writer_options():
    existing = "id;x\n1;1,50\n2;NULL\n"
    res = run(STEPS, {"a.csv": "id,x\n3,2.5\n", "out.csv": existing})
    assert res.outputs["out.csv"] == "id;x\n1;1,50\n2;NULL\n3;2,5\n"
    again = run(STEPS, {"a.csv": "id,x\n3,2.5\n", "out.csv": res.outputs["out.csv"]})
    assert again.outputs == res.outputs
