"""Boundary tests s17_s21: write_jsonl -> merge mode."""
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


def rep(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


STEPS = [
    {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"a.b": "int", "v": "str"}},
    {"id": "w", "op": "write_jsonl", "path": "out.jsonl", "nest": True, "mode": "merge", "key": ["a.b"]},
]


def test_nested_merge_by_flat_key():
    res = run(STEPS, {"a.csv": "a.b,v\n1,y\n2,z\n", "out.jsonl": '{"a":{"b":1},"v":"x"}\n'})
    assert res.outputs["out.jsonl"] == '{"a":{"b":1},"v":"y"}\n{"a":{"b":2},"v":"z"}\n'
    assert rep(res)[1] == ("w", 2, 2, 2, 0, 0)
