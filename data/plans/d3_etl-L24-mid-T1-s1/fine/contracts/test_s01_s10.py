"""Boundary tests s01_s10: core engine -> window."""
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


def pipeline(schema, window):
    return [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema},
        {"id": "win", "op": "window", **window},
        {"id": "w", "op": "write_csv", "path": "out.csv"},
    ]


def test_desc_nulls_first_partitions_and_input_order():
    win = {"partition": ["g"], "order": [["v", "desc"]],
           "fns": {"rn": {"fn": "row_number"}, "rk": {"fn": "rank"},
                   "l": {"fn": "lag", "col": "v"}, "s": {"fn": "running_sum", "col": "v"}}}
    res = run(pipeline({"g": "str", "v": "int"}, win), {"a.csv": "g,v\na,2\nb,5\na,\na,2\nb,1\n"})
    assert res.outputs["out.csv"] == (
        "g,v,rn,rk,l,s\na,2,2,2,,2\nb,5,1,1,,5\na,,1,1,,\na,2,3,2,2,4\nb,1,2,2,5,6\n")
    assert rep(res)[1] == ("win", 5, 5, 5, 0, 0)


def test_decimal_running_sum_keeps_scale():
    win = {"partition": [], "order": [["v", "asc"]], "fns": {"s": {"fn": "running_sum", "col": "v"}}}
    res = run(pipeline({"v": "decimal"}, win), {"a.csv": "v\n1.5\n2.25\n"})
    assert res.outputs["out.csv"] == "v,s\n1.5,1.5\n2.25,3.75\n"


def test_window_validation():
    base = {"partition": ["g"], "order": [["v", "asc"]]}
    assert validate(pipeline({"g": "str", "v": "str"}, {**base, "fns": {"s": {"fn": "running_sum", "col": "v"}}})) == [("BAD_TYPE", "win")]
    assert validate(pipeline({"g": "str", "v": "int"}, {**base, "fns": {"s": {"fn": "avg", "col": "v"}}})) == [("BAD_STEP", "win")]
    assert validate(pipeline({"g": "str", "v": "int"}, {"partition": ["g"], "order": [["zz", "asc"]], "fns": {"n": {"fn": "row_number"}}})) == [("UNKNOWN_COLUMN", "win")]
