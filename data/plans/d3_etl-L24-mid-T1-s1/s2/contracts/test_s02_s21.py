"""Boundary tests s02_s21: JSON Lines parsing -> merge writer."""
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
    {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "v": "decimal"}},
    {"id": "w", "op": "write_jsonl", "path": "out.jsonl", "mode": "merge", "key": ["id"]},
]


def test_jsonl_merge_replaces_in_place_and_keeps_scale():
    existing = '{"id":1,"v":"1.50"}\n{"id":2,"v":"2.00"}\n'
    res = run(STEPS, {"a.csv": "id,v\n2,9.99\n3,0.10\n", "out.jsonl": existing})
    assert res.outputs["out.jsonl"] == '{"id":1,"v":"1.50"}\n{"id":2,"v":"9.99"}\n{"id":3,"v":"0.10"}\n'
    again = run(STEPS, {"a.csv": "id,v\n2,9.99\n3,0.10\n", "out.jsonl": res.outputs["out.jsonl"]})
    assert again.outputs == res.outputs
