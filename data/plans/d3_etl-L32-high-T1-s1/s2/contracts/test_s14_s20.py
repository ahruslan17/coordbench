"""Boundary tests s14_s20: new-column helper / unpivot <-> split and the new-name rule."""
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


def codes(steps):
    return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


R = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "tags": "str"}}


def test_split_drops_extra_parts_and_null_gives_nulls():
    steps = [R, {"id": "s", "op": "split", "column": "tags", "sep": ";", "into": ["t1", "t2"]},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.csv": "id,tags\n1,a;b;c\n2,\n"})
    assert res.outputs["out.csv"] == "id,tags,t1,t2\n1,a;b;c,a,b\n2,,,\n"
    assert report(res)[1] == ("s", 2, 2, 2, 0, 0)


def test_split_into_existing_or_repeated_names_is_bad_step():
    assert codes([R, {"id": "s", "op": "split", "column": "tags", "sep": ";", "into": ["id"]}]) == ["BAD_STEP"]
    assert "BAD_STEP" in codes([R, {"id": "s", "op": "split", "column": "tags", "sep": ";", "into": ["t", "t"]}])


def test_unpivot_value_col_existing_is_bad_step():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"r": "str", "x": "int", "y": "int"}},
             {"id": "u", "op": "unpivot", "keep": ["r"], "columns": ["x", "y"], "name_col": "metric",
              "value_col": "x"}]
    assert codes(steps) == ["BAD_STEP"]
