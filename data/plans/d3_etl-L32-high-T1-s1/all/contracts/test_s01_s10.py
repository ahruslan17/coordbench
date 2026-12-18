"""Boundary tests s01_s10: core <-> group."""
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


def pipeline(schema, by, aggs):
    return [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema},
            {"id": "g", "op": "group", "by": by, "aggs": aggs},
            {"id": "w", "op": "write_csv", "path": "out.csv"}]


def test_decimal_sum_scale_and_min_max_as_written():
    steps = pipeline({"g": "str", "x": "decimal"}, ["g"],
                     {"s": {"fn": "sum", "col": "x"}, "lo": {"fn": "min", "col": "x"}, "hi": {"fn": "max", "col": "x"}})
    res = run(steps, {"a.csv": "g,x\nb,1.50\na,1.5\na,2.25\nb,2.5\n"})
    assert res.outputs["out.csv"] == "g,s,lo,hi\na,3.75,1.5,2.25\nb,4.00,1.50,2.5\n"
    assert report(res)[1] == ("g", 4, 2, 4, 0, 0)


def test_avg_half_even():
    steps = pipeline({"g": "str", "x": "decimal"}, ["g"], {"a": {"fn": "avg", "col": "x"}})
    res = run(steps, {"a.csv": "g,x\na,0.125\na,0.125\n"})
    assert res.outputs["out.csv"] == "g,a\na,0.12\n"


def test_only_nulls_group():
    steps = pipeline({"g": "str", "v": "int"}, ["g"],
                     {"s": {"fn": "sum", "col": "v"}, "c": {"fn": "count", "col": "v"}, "n": {"fn": "count"},
                      "d": {"fn": "count_distinct", "col": "v"}, "m": {"fn": "max", "col": "v"}})
    res = run(steps, {"a.csv": "g,v\na,\n"})
    assert res.outputs["out.csv"] == "g,s,c,n,d,m\na,,0,1,0,\n"


def test_int_keys_sort_numerically():
    steps = pipeline({"g": "int", "v": "int"}, ["g"], {"n": {"fn": "count"}})
    res = run(steps, {"a.csv": "g,v\n10,1\n9,1\n,1\n"})
    assert res.outputs["out.csv"] == "g,n\n9,1\n10,1\n,1\n"


def test_group_validation():
    def codes(aggs):
        return [i.code for i in sensorium.Pipeline({"steps": pipeline({"g": "str", "v": "int"}, ["g"], aggs)},
                                                   Clock()).validate()]
    assert codes({"s": {"fn": "sum", "col": "g"}}) == ["BAD_TYPE"]
    assert codes({"s": {"fn": "median", "col": "v"}}) == ["BAD_STEP"]
    assert codes({"s": {"fn": "max", "col": "zz"}}) == ["UNKNOWN_COLUMN"]
