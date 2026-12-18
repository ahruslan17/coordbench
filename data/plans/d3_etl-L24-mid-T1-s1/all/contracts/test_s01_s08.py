"""Boundary tests s01_s08: readers -> primary keys."""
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
TEXT = "id,name\n1,a\n2,b\n1,c\n3,d\n2,e\n"


def reader(**kw):
    return {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "name": "str"}, **kw}


def test_policy_last_keeps_position_of_last_occurrence():
    res = run([reader(key=["id"], on_duplicate="last"), W], {"a.csv": TEXT})
    assert res.outputs["out.csv"] == "id,name\n1,c\n3,d\n2,e\n"
    assert rep(res)[0] == ("r", 5, 3, 3, 2, 0)


def test_policy_first_filters_duplicates():
    res = run([reader(key=["id"], on_duplicate="first"), W], {"a.csv": TEXT})
    assert res.outputs["out.csv"] == "id,name\n1,a\n2,b\n3,d\n"
    assert rep(res)[0] == ("r", 5, 3, 3, 2, 0)


def test_null_key_checked_first_on_composite_key():
    r = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"a": "int", "b": "int"}, "key": ["a", "b"]}
    res = run([r, W], {"a.csv": "a,b\n1,\n1,\n1,2\n"})
    assert res.outputs["out.csv"] == "a,b\n1,2\n"
    assert rej(res) == [("r", "a.csv", 2, "NULL_KEY"), ("r", "a.csv", 3, "NULL_KEY")]


def test_key_validation():
    issues = sensorium.Pipeline({"steps": [reader(key=["zz"])]}, Clock()).validate()
    assert [(i.code, i.step) for i in issues] == [("UNKNOWN_COLUMN", "r")]
    issues = sensorium.Pipeline({"steps": [reader(key=["id"], on_duplicate="keep")]}, Clock()).validate()
    assert [(i.code, i.step) for i in issues] == [("BAD_STEP", "r")]
