"""Boundary tests s01_s27: core ordering <-> top."""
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


def pipeline(schema=None, **params):
    return [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema or {"g": "str", "v": "int"}},
            {"id": "t", "op": "top", "by": "v", **params},
            {"id": "w", "op": "write_csv", "path": "out.csv"}]


def test_ascending_per_group_null_group_last():
    res = run(pipeline(n=1, desc=False, group="g"), {"a.csv": "g,v\nb,1\na,5\n,7\na,2\nb,\n"})
    assert res.outputs["out.csv"] == "g,v\na,2\nb,1\n,7\n"
    assert report(res)[1] == ("t", 5, 3, 3, 2, 0)


def test_defaults_n5_desc():
    res = run(pipeline(), {"a.csv": "g,v\na,1\na,2\na,3\na,4\na,5\na,6\n"})
    assert res.outputs["out.csv"] == "g,v\na,6\na,5\na,4\na,3\na,2\n"


def test_n_zero_filters_everything():
    res = run(pipeline(n=0), {"a.csv": "g,v\na,1\n"})
    assert res.outputs["out.csv"] == "g,v\n"
    assert report(res)[1] == ("t", 1, 0, 0, 1, 0)


def test_top_validation():
    def codes(steps):
        return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]
    assert codes(pipeline(schema={"g": "str", "v": "str"})) == ["BAD_TYPE"]
    assert codes(pipeline(n=-1)) == ["BAD_STEP"]
