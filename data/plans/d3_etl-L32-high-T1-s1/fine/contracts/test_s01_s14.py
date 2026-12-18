"""Boundary tests s01_s14: core schema/stream model <-> pivot and unpivot."""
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


def pivot(agg, kt="str", after=None):
    return ([{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"r": "str", "k": kt, "v": "int"}},
             {"id": "p", "op": "pivot", "index": "r", "column": "k", "value": "v", "agg": agg}]
            + (after or []) + [{"id": "w", "op": "write_csv", "path": "out.csv"}])


def test_pivot_count_null_index_last():
    res = run(pivot("count"), {"a.csv": "r,k,v\na,x,1\na,x,\nb,y,2\n,x,3\n"})
    assert res.outputs["out.csv"] == "r,x,y\na,1,0\nb,0,1\n,1,0\n"
    assert report(res)[1] == ("p", 4, 3, 4, 0, 0)


def test_pivot_first_skips_nulls():
    res = run(pivot("first"), {"a.csv": "r,k,v\na,x,\na,x,5\na,x,6\n"})
    assert res.outputs["out.csv"] == "r,x\na,5\n"


def test_pivot_columns_in_typed_order():
    res = run(pivot("sum", kt="int"), {"a.csv": "r,k,v\na,10,1\na,9,2\n"})
    assert res.outputs["out.csv"] == "r,9,10\na,2,1\n"


def test_open_schema_lets_downstream_reference_pivoted_columns():
    steps = pivot("sum", after=[{"id": "s", "op": "select", "columns": ["r", "x"]}])
    assert sensorium.Pipeline({"steps": steps}, Clock()).validate() == []
    res = run(steps, {"a.csv": "r,k,v\na,x,1\na,y,2\n"})
    assert res.outputs["out.csv"] == "r,x\na,1\n"


def test_unpivot_emits_nulls():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"r": "str", "x": "int", "y": "int"}},
             {"id": "u", "op": "unpivot", "keep": ["r"], "columns": ["x", "y"], "name_col": "metric", "value_col": "value"},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.csv": "r,x,y\na,,2\n"})
    assert res.outputs["out.csv"] == "r,metric,value\na,x,\na,y,2\n"
    assert report(res)[1] == ("u", 1, 2, 1, 0, 0)


def test_unpivot_validation():
    def codes(schema, name_col="metric"):
        steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema},
                 {"id": "u", "op": "unpivot", "keep": ["r"], "columns": ["x", "y"], "name_col": name_col,
                  "value_col": "value"}]
        return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]
    assert codes({"r": "str", "x": "int", "y": "str"}) == ["BAD_TYPE"]
    assert codes({"r": "str", "x": "int", "y": "int"}, name_col="r") == ["BAD_STEP"]
