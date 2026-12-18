"""Boundary tests s01_s09: core engine -> join."""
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


def steps(right_schema, **join):
    return [
        {"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int", "name": "str"}},
        {"id": "rr", "op": "read_csv", "path": "r.csv", "schema": right_schema},
        {"id": "j", "op": "join", "input": "l", "right": "rr", "on": [["id", "rid"]], **join},
        {"id": "w", "op": "write_csv", "path": "out.csv"},
    ]


def test_inner_many_matches_and_null_keys():
    res = run(steps({"rid": "int", "dept": "str"}, how="inner"),
              {"l.csv": "id,name\n1,a\n,b\n2,c\n1,d\n", "r.csv": "rid,dept\n1,x\n1,y\n,n\n3,z\n"})
    assert res.outputs["out.csv"] == "id,name,dept\n1,a,x\n1,a,y\n1,d,x\n1,d,y\n"
    assert rep(res)[2] == ("j", 4, 4, 2, 2, 0)


def test_left_with_custom_suffix():
    res = run(steps({"rid": "int", "name": "str", "v": "int"}, how="left", suffix="_x"),
              {"l.csv": "id,name\n1,a\n2,b\n", "r.csv": "rid,name,v\n1,R,9\n"})
    assert res.outputs["out.csv"] == "id,name,name_x,v\n1,a,R,9\n2,b,,\n"
    assert rep(res)[2] == ("j", 2, 2, 2, 0, 0)


def test_join_validation():
    s = steps({"rid": "int"}, how="inner")
    s[2]["right"] = "nope"
    assert validate(s) == [("UNKNOWN_STEP", "j")]
    s = steps({"zz": "int"}, how="inner")
    assert validate(s) == [("UNKNOWN_COLUMN", "j")]
    s = steps({"rid": "str"}, how="inner")
    assert validate(s) == [("BAD_TYPE", "j")]
    s = steps({"rid": "int"}, how="outer")
    assert validate(s) == [("BAD_STEP", "j")]
