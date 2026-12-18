"""Boundary tests s01_s11: core multi-input references <-> join."""
import datetime

import sensorium

UTC = datetime.timezone.utc


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)

    def now(self):
        return self._now


def run(steps, inputs, clock=None, state=None, **top):
    return sensorium.Pipeline({"steps": steps, **top}, clock or Clock(), state).run(inputs)


def report(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def steps(how, right="rr", rschema=None):
    return [{"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int", "name": "str"}},
            {"id": "rr", "op": "read_csv", "path": "r.csv", "schema": rschema or {"rid": "int", "v": "str"}},
            {"id": "j", "op": "join", "input": "l", "right": right, "on": [["id", "rid"]], "how": how},
            {"id": "w", "op": "write_csv", "path": "out.csv"}]


INPUTS = {"l.csv": "id,name\n1,a\n,b\n2,c\n", "r.csv": "rid,v\n1,x\n1,y\n,z\n"}


def test_inner_multiple_matches_and_null_keys():
    res = run(steps("inner"), INPUTS)
    assert res.outputs["out.csv"] == "id,name,v\n1,a,x\n1,a,y\n"
    assert report(res)[2] == ("j", 3, 2, 1, 2, 0)


def test_left_join_counts_every_left_row_as_used():
    res = run(steps("left"), INPUTS)
    assert res.outputs["out.csv"] == "id,name,v\n1,a,x\n1,a,y\n,b,\n2,c,\n"
    assert report(res)[2] == ("j", 3, 4, 3, 0, 0)


def test_join_validation():
    def codes(s):
        return [i.code for i in sensorium.Pipeline({"steps": s}, Clock()).validate()]
    assert codes(steps("inner", right="nope")) == ["UNKNOWN_STEP"]
    assert codes(steps("inner", rschema={"rid": "str", "v": "str"})) == ["BAD_TYPE"]
    assert codes(steps("outer")) == ["BAD_STEP"]
