"""Boundary tests s01_s06: readers -> schema evolution."""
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


def validate(steps):
    return [(i.code, i.step) for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def test_csv_missing_columns_default_or_null():
    r = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "name": "str", "n": "int"},
         "defaults": {"n": "7"}}
    res = run([r, W], {"a.csv": "id\n1\n2\n"})
    assert res.outputs["out.csv"] == "id,name,n\n1,,7\n2,,7\n"
    assert res.rejects == []


def test_jsonl_defaults_and_extra_error():
    r = {"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"id": "int", "s": "str"},
         "defaults": {"s": "x"}, "on_extra": "error"}
    text = '{"id":1}\n{"id":2,"s":null}\n{"id":3,"a":{"c":1}}\n'
    res = run([r, W], {"a.jsonl": text})
    assert res.outputs["out.csv"] == "id,s\n1,x\n2,\n"
    assert rej(res) == [("r", "a.jsonl", 3, "EXTRA_COLUMN")]
    assert rep(res)[0] == ("r", 3, 2, 2, 0, 1)


def test_read_fixed_ignores_options():
    r = {"id": "r", "op": "read_fixed", "path": "a.txt", "fields": [{"name": "v", "start": 0, "width": 1, "type": "int"}],
         "defaults": {"v": "1"}, "on_extra": "error"}
    assert validate([r]) == []
    res = run([r, W], {"a.txt": "5\n"})
    assert res.outputs["out.csv"] == "v\n5\n"


def test_validation_of_options():
    base = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}}
    assert validate([{**base, "defaults": {"zz": "1"}}]) == [("UNKNOWN_COLUMN", "r")]
    assert validate([{**base, "defaults": {"id": "7x"}}]) == [("BAD_TYPE", "r")]
    assert validate([{**base, "on_extra": "drop"}]) == [("BAD_STEP", "r")]
