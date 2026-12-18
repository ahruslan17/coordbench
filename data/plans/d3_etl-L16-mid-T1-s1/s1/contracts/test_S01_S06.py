"""Boundary tests S01 -> S06 (group)."""
import datetime

import freightflow
from freightflow.registry import OPS

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def pipeline(steps):
    return freightflow.Pipeline({"steps": steps, "max_reject_ratio": 1.0}, Clock())


def test_registered():
    assert OPS["group"].is_reader is False


def test_numeric_key_order_decimal_scale_half_even():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"k": "int", "d": "decimal"}},
             {"id": "g", "op": "group", "by": ["k"],
              "aggs": {"s": {"fn": "sum", "col": "d"}, "a": {"fn": "avg", "col": "d"},
                       "mx": {"fn": "max", "col": "d"}, "cd": {"fn": "count_distinct", "col": "d"}}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = pipeline(steps).run({"a.csv": "k,d\n10,0.30\n9,0.10\n10,0.45\n9,0.15\n,\n"})
    assert res.outputs["out.csv"] == (
        "k,s,a,mx,cd\n9,0.25,0.12,0.15,2\n10,0.75,0.38,0.45,2\n,,,,0\n")
    g = [r for r in res.report if r.step == "g"][0]
    assert (g.rows_in, g.rows_out, g.rows_used, g.filtered, g.rejected) == (5, 3, 5, 0, 0)


def test_sum_scale_is_max_and_min_timestamp():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"d": "decimal", "t": "timestamp"}},
             {"id": "g", "op": "group", "by": [],
              "aggs": {"s": {"fn": "sum", "col": "d"}, "t0": {"fn": "min", "col": "t"}, "n": {"fn": "count"}}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = pipeline(steps).run({"a.csv": "d,t\n1.5,2024-01-01T10:00:00+02:00\n2.250,2024-01-01T09:00:00Z\n"})
    assert res.outputs["out.csv"] == "s,t0,n\n3.750,2024-01-01T08:00:00Z,2\n"


def test_multi_key_nulls_last_per_component():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"a": "str", "b": "int"}},
             {"id": "g", "op": "group", "by": ["a", "b"], "aggs": {"n": {"fn": "count"}}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = pipeline(steps).run({"a.csv": "a,b\nx,\nx,2\n,1\nx,1\n"})
    assert res.outputs["out.csv"] == "a,b,n\nx,1,1\nx,2,1\nx,,1\n,1,1\n"


def test_validation():
    base = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"s": "str"}}]
    issues = pipeline(base + [{"id": "g", "op": "group", "by": ["s"], "aggs": {"x": {"fn": "sum", "col": "s"}}}]).validate()
    assert [(i.code, i.step) for i in issues] == [("BAD_TYPE", "g")]
    issues = pipeline(base + [{"id": "g", "op": "group", "by": ["zz"], "aggs": {}}]).validate()
    assert [(i.code, i.step) for i in issues] == [("UNKNOWN_COLUMN", "g")]
    issues = pipeline(base + [{"id": "g", "op": "group", "by": ["s"], "aggs": {"x": {"fn": "median", "col": "s"}}}]).validate()
    assert [(i.code, i.step) for i in issues] == [("BAD_STEP", "g")]
