"""Boundary tests S01 -> S08 (group op, ordering and report)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


R = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"g": "str", "v": "int"}}
W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def run(steps, inputs):
    return freightflow.Pipeline({"steps": steps}, Clock()).run(inputs)


def rep(res):
    return [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report]


def test_group_order_and_report():
    g = {"id": "g", "op": "group", "by": ["g"],
         "aggs": {"n": {"fn": "count"}, "s": {"fn": "sum", "col": "v"}, "a": {"fn": "avg", "col": "v"}}}
    res = run([R, g, W], {"a.csv": "g,v\nb,2\na,1\na,3\n"})
    assert res.outputs["out.csv"] == "g,n,s,a\na,2,4,2.0000\nb,1,2,2.0000\n"
    assert rep(res) == [("r", 3, 3, 3, 0, 0), ("g", 3, 2, 3, 0, 0), ("w", 2, 2, 2, 0, 0)]


def test_null_group_last_and_null_aggregates():
    g = {"id": "g", "op": "group", "by": ["g"],
         "aggs": {"s": {"fn": "sum", "col": "v"}, "c": {"fn": "count_distinct", "col": "v"}, "n": {"fn": "count", "col": "v"}}}
    res = run([R, g, W], {"a.csv": "g,v\n,1\na,\nb,\n"})
    assert res.outputs["out.csv"] == "g,s,c,n\na,,0,0\nb,,0,0\n,1,1,1\n"


def test_sum_on_str_is_bad_type():
    p = freightflow.Pipeline({"steps": [R, {"id": "g", "op": "group", "by": ["g"],
                                            "aggs": {"s": {"fn": "sum", "col": "g"}}}]}, Clock())
    assert [i.code for i in p.validate()] == ["BAD_TYPE"]
