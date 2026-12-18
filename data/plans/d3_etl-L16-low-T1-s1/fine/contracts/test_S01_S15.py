"""Boundary tests S01 (core) -> S15 (top)."""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}
R = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"g": "str", "v": "int"}}


def run(steps, inputs, state=None, **top):
    d = {"steps": steps, "max_reject_ratio": 1.0}
    d.update(top)
    return sensorium.Pipeline(d, Clock(), state).run(inputs)


def rep(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def codes(steps):
    return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def top(**p):
    t = {"id": "t", "op": "top"}
    t.update(p)
    return t


def test_default_n_is_five():
    text = "g,v\n" + "".join("a,%d\n" % i for i in range(1, 8))
    res = run([R, top(by="v"), W], {"a.csv": text})
    assert res.outputs["out.csv"] == "g,v\na,7\na,6\na,5\na,4\na,3\n"
    assert rep(res)[1] == ("t", 7, 5, 5, 2, 0)


def test_ascending_ties_by_input_order():
    res = run([R, top(by="v", n=2, desc=False), W], {"a.csv": "g,v\na,2\nb,1\nc,1\nd,3\n"})
    assert res.outputs["out.csv"] == "g,v\nb,1\nc,1\n"


def test_null_group_last():
    res = run([R, top(by="v", n=1, group="g"), W], {"a.csv": "g,v\n,9\nb,1\na,2\n"})
    assert res.outputs["out.csv"] == "g,v\na,2\nb,1\n,9\n"


def test_validation():
    assert codes([R, top(by="g")]) == ["BAD_TYPE"]
    assert codes([R, top(by="zz")]) == ["UNKNOWN_COLUMN"]
    assert codes([R, top(by="v", group="zz")]) == ["UNKNOWN_COLUMN"]
