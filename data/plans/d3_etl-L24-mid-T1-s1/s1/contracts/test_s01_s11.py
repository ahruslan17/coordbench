"""Boundary tests s01_s11: core engine -> dedupe."""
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


def pipeline(keep, schema=None):
    return [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema or {"k": "str", "v": "int"}},
        {"id": "d", "op": "dedupe", "key": ["k"], "keep": keep},
        {"id": "w", "op": "write_csv", "path": "out.csv"},
    ]


def test_keep_last_at_first_position():
    res = run(pipeline("last"), {"a.csv": "k,v\na,1\nb,2\na,3\n"})
    assert res.outputs["out.csv"] == "k,v\na,3\nb,2\n"
    assert rep(res)[1] == ("d", 3, 2, 2, 1, 0)


def test_min_null_never_wins_and_all_null_group():
    res = run(pipeline({"min": "v"}), {"a.csv": "k,v\na,\na,5\na,2\nb,\nb,\n"})
    assert res.outputs["out.csv"] == "k,v\na,2\nb,\n"
    assert rep(res)[1] == ("d", 5, 2, 2, 3, 0)


def test_max_ties_keep_earliest():
    res = run(pipeline({"max": "v"}, {"k": "str", "v": "int", "t": "str"}), {"a.csv": "k,v,t\na,3,x\na,3,y\n"})
    assert res.outputs["out.csv"] == "k,v,t\na,3,x\n"


def test_dedupe_validation():
    assert validate(pipeline("middle")) == [("BAD_STEP", "d")]
    assert validate(pipeline({"max": "zz"})) == [("UNKNOWN_COLUMN", "d")]
