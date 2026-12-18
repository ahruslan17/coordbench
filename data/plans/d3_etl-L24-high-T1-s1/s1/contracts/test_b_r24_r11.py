"""Boundary tests R24 (engine core) -> R11 (pivot / unpivot)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def run(step, text, schema):
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema}, step,
             {"id": "w", "op": "write_csv", "path": "o.csv"}]
    return ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": text})


SCHEMA = {"r": "str", "k": "int", "v": "decimal"}


def test_pivot_null_index_last_numeric_column_order_count():
    step = {"id": "p", "op": "pivot", "index": "r", "column": "k", "value": "v", "agg": "count"}
    res = run(step, "r,k,v\nb,10,1.0\n,2,2.0\na,2,\nb,,3.0\n", SCHEMA)
    assert res.outputs["o.csv"] == "r,2,10\na,0,0\nb,0,1\n,1,0\n"
    p = [x for x in res.report if x.step == "p"][0]
    assert (p.rows_in, p.rows_out, p.rows_used, p.filtered) == (4, 3, 3, 1)


def test_pivot_sum_keeps_decimal_scale_and_null_cells():
    step = {"id": "p", "op": "pivot", "index": "r", "column": "k", "value": "v", "agg": "sum"}
    res = run(step, "r,k,v\na,1,1.5\na,1,2.25\nb,2,\n", SCHEMA)
    assert res.outputs["o.csv"] == "r,1,2\na,3.75,\nb,,\n"


def test_unpivot_type_mismatch_is_validation_issue():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": SCHEMA},
             {"id": "u", "op": "unpivot", "keep": ["r"], "columns": ["k", "v"], "name_col": "n", "value_col": "x"}]
    assert [i.code for i in ff.Pipeline({"steps": steps}, Clock()).validate()] == ["BAD_TYPE"]
