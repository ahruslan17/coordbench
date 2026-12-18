"""Boundary tests s01_s19: core engine -> top."""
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


def pipeline(schema, **top):
    return [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema},
        {"id": "t", "op": "top", **top},
        {"id": "w", "op": "write_csv", "path": "out.csv"},
    ]


def test_ascending_groups_null_group_last():
    res = run(pipeline({"g": "str", "v": "int"}, by="v", n=1, desc=False, group="g"),
              {"a.csv": "g,v\nb,3\n,1\na,2\na,1\nb,\n"})
    assert res.outputs["out.csv"] == "g,v\na,1\nb,3\n,1\n"
    assert rep(res)[1] == ("t", 5, 3, 3, 2, 0)


def test_n_zero_filters_everything():
    res = run(pipeline({"v": "int"}, by="v", n=0), {"a.csv": "v\n1\n2\n"})
    assert res.outputs["out.csv"] == "v\n"
    assert rep(res)[1] == ("t", 2, 0, 0, 2, 0)


def test_default_n_is_five_and_desc():
    res = run(pipeline({"v": "decimal"}, by="v"), {"a.csv": "v\n1.0\n7.5\n3.0\n9.0\n2.0\n8.0\n"})
    assert res.outputs["out.csv"] == "v\n9.0\n8.0\n7.5\n3.0\n2.0\n"


def test_top_validation():
    assert validate(pipeline({"v": "str"}, by="v")) == [("BAD_TYPE", "t")]
    assert validate(pipeline({"v": "int"}, by="zz")) == [("UNKNOWN_COLUMN", "t")]
