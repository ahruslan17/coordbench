"""Boundary tests s01_s12: core engine -> pivot / unpivot."""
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


def pipeline(schema, step):
    return [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema},
        {"id": "p", **step},
        {"id": "w", "op": "write_csv", "path": "out.csv"},
    ]


PIV = {"op": "pivot", "index": "r", "column": "k", "value": "v"}


def test_pivot_count_typed_order_and_null_index_last():
    res = run(pipeline({"r": "str", "k": "int", "v": "int"}, {**PIV, "agg": "count"}),
              {"a.csv": "r,k,v\nb,10,1\na,9,\n,9,4\nb,9,2\n"})
    assert res.outputs["out.csv"] == "r,9,10\na,0,0\nb,1,1\n,1,0\n"
    assert rep(res)[1] == ("p", 4, 3, 4, 0, 0)


def test_pivot_first_takes_first_non_null():
    res = run(pipeline({"r": "str", "k": "str", "v": "int"}, {**PIV, "agg": "first"}),
              {"a.csv": "r,k,v\na,x,\na,x,5\na,x,6\n"})
    assert res.outputs["out.csv"] == "r,x\na,5\n"


def test_unpivot_keep_order_and_nulls():
    step = {"op": "unpivot", "keep": ["r", "id"], "columns": ["y", "x"], "name_col": "m", "value_col": "val"}
    res = run(pipeline({"id": "int", "r": "str", "x": "int", "y": "int"}, step), {"a.csv": "id,r,x,y\n1,a,,2\n"})
    assert res.outputs["out.csv"] == "r,id,m,val\na,1,y,2\na,1,x,\n"
    assert rep(res)[1] == ("p", 1, 2, 1, 0, 0)


def test_type_issues():
    step = {"op": "unpivot", "keep": [], "columns": ["x", "s"], "name_col": "m", "value_col": "val"}
    assert validate(pipeline({"x": "int", "s": "str"}, step)) == [("BAD_TYPE", "p")]
    assert validate(pipeline({"r": "str", "k": "str", "v": "str"}, {**PIV, "agg": "sum"})) == [("BAD_TYPE", "p")]
