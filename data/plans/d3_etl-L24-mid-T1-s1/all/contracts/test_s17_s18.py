"""Boundary tests s17_s18: write_jsonl -> partitioned output."""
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


def test_jsonl_partition_by_utc_date_with_nest():
    steps = [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"ts": "timestamp", "a.b": "int"}},
        {"id": "w", "op": "write_jsonl", "path": "o/x.jsonl", "partition_by": "ts", "nest": True},
    ]
    res = run(steps, {"a.csv": "ts,a.b\n2024-01-01T23:30:00-02:00,1\n2024-01-01T10:00:00Z,2\n"})
    assert list(res.outputs) == ["o/ts=2024-01-01/part.jsonl", "o/ts=2024-01-02/part.jsonl"]
    assert res.outputs["o/ts=2024-01-01/part.jsonl"] == '{"a":{"b":2}}\n'
    assert res.outputs["o/ts=2024-01-02/part.jsonl"] == '{"a":{"b":1}}\n'
