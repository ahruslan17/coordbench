"""Boundary tests s19_s20: lookup <-> new-column rule and explode."""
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


def test_lookup_output_existing_is_bad_step():
    steps = [{"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int", "code": "str"}},
             {"id": "t", "op": "read_csv", "path": "t.csv", "schema": {"from": "str", "to": "str"}},
             {"id": "k", "op": "lookup", "input": "l", "table": "t", "column": "code", "output": "id", "default": None}]
    assert [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()] == ["BAD_STEP"]


def test_explode_then_lookup():
    steps = [{"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int", "tags": "str"}},
             {"id": "e", "op": "explode", "column": "tags", "sep": ";"},
             {"id": "t", "op": "read_csv", "path": "t.csv", "schema": {"from": "str", "to": "str"}},
             {"id": "k", "op": "lookup", "input": "e", "table": "t", "column": "tags", "output": "name",
              "default": "?"},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"l.csv": "id,tags\n1,x;y\n2,\n3,z\n", "t.csv": "from,to\nx,X\nz,Z\n"})
    assert res.outputs["out.csv"] == "id,tags,name\n1,x,X\n1,y,?\n2,,?\n3,z,Z\n"
    assert report(res)[1] == ("e", 3, 4, 3, 0, 0)
    assert report(res)[3] == ("k", 4, 4, 4, 0, 0)
