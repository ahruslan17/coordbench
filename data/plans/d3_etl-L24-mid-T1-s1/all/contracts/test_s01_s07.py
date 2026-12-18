"""Boundary tests s01_s07: readers -> allowed values."""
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


def rej(res):
    return [(r.step, r.source, r.line, r.code) for r in res.rejects]


W = {"id": "w", "op": "write_csv", "path": "out.csv"}
ALLOWED = {"type": "str", "allowed": ["a", "b"]}


def test_csv_null_passes_and_case_sensitive():
    r = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "s": ALLOWED}}
    res = run([r, W], {"a.csv": "id,s\n1,a\n2,\n3,B\n"})
    assert res.outputs["out.csv"] == "id,s\n1,a\n2,\n"
    assert rej(res) == [("r", "a.csv", 4, "NOT_ALLOWED")]
    assert "s" in res.rejects[0].detail
    assert rep(res)[0] == ("r", 3, 2, 2, 0, 1)


def test_jsonl_and_fixed_use_the_same_check():
    rj = {"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"s": ALLOWED}}
    res = run([rj, W], {"a.jsonl": '{"s":"c"}\n{"s":"b"}\n'})
    assert res.outputs["out.csv"] == "s\nb\n"
    assert rej(res) == [("r", "a.jsonl", 1, "NOT_ALLOWED")]
    rf = {"id": "r", "op": "read_fixed", "path": "a.txt",
          "fields": [{"name": "s", "start": 0, "width": 1, "type": {"type": "str", "allowed": ["A"], "ignore_case": True}}]}
    res = run([rf, W], {"a.txt": "a\nz\n"})
    assert res.outputs["out.csv"] == "s\nA\n"
    assert rej(res) == [("r", "a.txt", 2, "NOT_ALLOWED")]
