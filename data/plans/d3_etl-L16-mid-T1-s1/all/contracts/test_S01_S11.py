"""Boundary tests S01 -> S11 (split / explode)."""
import datetime

import freightflow

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def pipeline(steps):
    return freightflow.Pipeline({"steps": steps, "max_reject_ratio": 1.0}, Clock())


READ = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "t": "str"}}


def test_split_extra_parts_dropped_and_null():
    steps = [READ, {"id": "s", "op": "split", "column": "t", "sep": "::", "into": ["a", "b"]},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = pipeline(steps).run({"a.csv": "id,t\n1,x::y::z\n2,\n"})
    assert res.outputs["out.csv"] == "id,t,a,b\n1,x::y::z,x,y\n2,,,\n"


def test_explode_order_and_counts():
    steps = [READ, {"id": "e", "op": "explode", "column": "t", "sep": "|"},
             {"id": "f", "op": "filter", "where": {"col": "id", "op": ">=", "value": 2}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = pipeline(steps).run({"a.csv": "id,t\n2,c|d\n1,a|b|c\n3,\n"})
    assert res.outputs["out.csv"] == "id,t\n2,c\n2,d\n3,\n"
    rep = {r.step: (r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report}
    assert rep["e"] == (3, 6, 3, 0, 0)
    assert rep["f"] == (6, 3, 3, 3, 0)


def test_validation():
    issues = pipeline([READ, {"id": "s", "op": "split", "column": "t", "sep": ",", "into": ["id"]}]).validate()
    assert [(i.code, i.step) for i in issues] == [("BAD_STEP", "s")]
    issues = pipeline([READ, {"id": "s", "op": "split", "column": "id", "sep": ",", "into": ["q"]}]).validate()
    assert [(i.code, i.step) for i in issues] == [("BAD_TYPE", "s")]
    issues = pipeline([READ, {"id": "e", "op": "explode", "column": "zz", "sep": ","}]).validate()
    assert [(i.code, i.step) for i in issues] == [("UNKNOWN_COLUMN", "e")]
