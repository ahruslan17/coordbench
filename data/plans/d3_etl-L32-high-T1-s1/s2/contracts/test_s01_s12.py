"""Boundary tests s01_s12: core ordering helpers <-> window."""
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


def pipeline(schema, partition, order, fns):
    return [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema},
            {"id": "win", "op": "window", "partition": partition, "order": order, "fns": fns},
            {"id": "w", "op": "write_csv", "path": "out.csv"}]


def test_desc_puts_nulls_first():
    steps = pipeline({"g": "str", "v": "int"}, ["g"], [["v", "desc"]], {"rn": {"fn": "row_number"}})
    res = run(steps, {"a.csv": "g,v\na,1\nb,5\na,\na,3\n"})
    assert res.outputs["out.csv"] == "g,v,rn\na,1,3\nb,5,1\na,,1\na,3,2\n"
    assert report(res)[1] == ("win", 4, 4, 4, 0, 0)


def test_lag_default_offset_without_partition():
    steps = pipeline({"v": "int"}, [], [["v", "asc"]], {"l": {"fn": "lag", "col": "v"}})
    res = run(steps, {"a.csv": "v\n3\n1\n2\n"})
    assert res.outputs["out.csv"] == "v,l\n3,2\n1,\n2,1\n"


def test_running_sum_decimal_and_rank_with_ties():
    steps = pipeline({"v": "decimal"}, [], [["v", "asc"]],
                     {"s": {"fn": "running_sum", "col": "v"}, "rk": {"fn": "rank"}})
    res = run(steps, {"a.csv": "v\n1.5\n1.5\n0.25\n"})
    assert res.outputs["out.csv"] == "v,s,rk\n1.5,1.75,2\n1.5,3.25,2\n0.25,0.25,1\n"


def test_window_validation():
    def codes(fns, schema=None):
        s = pipeline(schema or {"g": "str", "v": "int"}, ["g"], [["v", "asc"]], fns)
        return [i.code for i in sensorium.Pipeline({"steps": s}, Clock()).validate()]
    assert codes({"x": {"fn": "ntile"}}) == ["BAD_STEP"]
    assert codes({"x": {"fn": "running_sum", "col": "g"}}) == ["BAD_TYPE"]
