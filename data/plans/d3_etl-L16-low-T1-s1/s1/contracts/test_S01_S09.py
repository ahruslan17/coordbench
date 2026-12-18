"""Boundary tests S01 (core) -> S09 (pivot / unpivot)."""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def run(steps, inputs, state=None, **top):
    d = {"steps": steps, "max_reject_ratio": 1.0}
    d.update(top)
    return sensorium.Pipeline(d, Clock(), state).run(inputs)


def rep(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def codes(steps):
    return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def reader(schema):
    return {"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema}


def pivot(agg):
    return {"id": "p", "op": "pivot", "index": "r", "column": "k", "value": "v", "agg": agg}


def test_count_missing_cell_is_zero():
    res = run([reader({"r": "str", "k": "str", "v": "int"}), pivot("count"), W], {"a.csv": "r,k,v\na,x,1\na,x,\nb,y,2\n"})
    assert res.outputs["out.csv"] == "r,x,y\na,1,0\nb,0,1\n"


def test_null_index_last_and_first_agg():
    res = run([reader({"r": "str", "k": "str", "v": "int"}), pivot("first"), W],
              {"a.csv": "r,k,v\n,x,5\nb,x,\nb,x,1\na,x,2\n"})
    assert res.outputs["out.csv"] == "r,x\na,2\nb,1\n,5\n"


def test_dynamic_columns_in_typed_order():
    res = run([reader({"r": "str", "k": "int", "v": "int"}), pivot("sum"), W], {"a.csv": "r,k,v\na,10,1\na,9,2\n"})
    assert res.outputs["out.csv"] == "r,9,10\na,2,1\n"


def test_unknown_schema_after_pivot_skips_column_checks():
    steps = [reader({"r": "str", "k": "str", "v": "int"}), pivot("sum"), {"id": "s", "op": "select", "columns": ["r", "x"]}, W]
    assert codes(steps) == []
    res = run(steps, {"a.csv": "r,k,v\na,x,1\na,y,2\n"})
    assert res.outputs["out.csv"] == "r,x\na,1\n"


def test_unpivot_nulls_kept_and_report():
    u = {"id": "u", "op": "unpivot", "keep": ["r"], "columns": ["x", "y"], "name_col": "m", "value_col": "val"}
    res = run([reader({"r": "str", "x": "int", "y": "int"}), u, W], {"a.csv": "r,x,y\na,1,\nb,3,4\n"})
    assert res.outputs["out.csv"] == "r,m,val\na,x,1\na,y,\nb,x,3\nb,y,4\n"
    assert rep(res)[1] == ("u", 2, 4, 2, 0, 0)


def test_validation_types():
    assert codes([reader({"r": "str", "k": "str", "v": "str"}), pivot("sum")]) == ["BAD_TYPE"]
    assert codes([reader({"r": "str", "k": "str", "v": "int"}), dict(pivot("avg"))]) == ["BAD_STEP"]
    u = {"id": "u", "op": "unpivot", "keep": ["r"], "columns": ["x", "y"], "name_col": "m", "value_col": "val"}
    assert codes([reader({"r": "str", "x": "int", "y": "str"}), u]) == ["BAD_TYPE"]
