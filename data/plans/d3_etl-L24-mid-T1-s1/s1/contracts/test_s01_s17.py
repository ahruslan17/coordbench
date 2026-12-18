"""Boundary tests s01_s17: core engine -> write_jsonl."""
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


def validate(steps):
    return [(i.code, i.step) for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def test_columns_order_unicode_and_passthrough():
    steps = [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"s": "str", "dt": "date", "n": "int"}},
        {"id": "w", "op": "write_jsonl", "path": "out.jsonl", "columns": ["n", "s"]},
        {"id": "w2", "op": "write_csv", "path": "all.csv"},
    ]
    res = run(steps, {"a.csv": "s,dt,n\nä,2024-03-07,1\n"})
    assert res.outputs["out.jsonl"] == '{"n":1,"s":"ä"}\n'
    assert res.outputs["all.csv"] == "s,dt,n\nä,2024-03-07,1\n"
    assert rep(res)[1] == ("w", 1, 1, 1, 0, 0)


def test_nest_multiple_keys():
    steps = [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"a.b": "int", "a.c": "int", "x": "int"}},
        {"id": "w", "op": "write_jsonl", "path": "out.jsonl", "nest": True},
    ]
    res = run(steps, {"a.csv": "a.b,a.c,x\n1,2,3\n"})
    assert res.outputs["out.jsonl"] == '{"a":{"b":1,"c":2},"x":3}\n'


def test_unknown_column():
    steps = [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"x": "int"}},
        {"id": "w", "op": "write_jsonl", "path": "out.jsonl", "columns": ["zz"]},
    ]
    assert validate(steps) == [("UNKNOWN_COLUMN", "w")]
