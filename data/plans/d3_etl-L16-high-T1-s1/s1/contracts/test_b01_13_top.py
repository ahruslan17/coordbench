"""Boundary tests S01 -> S13 (top op)."""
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


def test_ties_keep_input_order_and_report():
    res = run([R, {"id": "t", "op": "top", "by": "v", "n": 2}, W], {"a.csv": "g,v\na,1\nb,2\nc,1\nd,1\ne,\n"})
    assert res.outputs["out.csv"] == "g,v\nb,2\na,1\n"
    assert rep(res)[1] == ("t", 5, 2, 2, 3, 0)


def test_grouped_and_ascending():
    res = run([R, {"id": "t", "op": "top", "by": "v", "n": 2, "group": "g"}, W],
              {"a.csv": "g,v\nb,4\na,1\nb,5\na,3\na,2\n,9\n"})
    assert res.outputs["out.csv"] == "g,v\na,3\na,2\nb,5\nb,4\n,9\n"
    res = run([R, {"id": "t", "op": "top", "by": "v", "n": 1, "desc": False}, W], {"a.csv": "g,v\na,3\nb,1\nc,1\n"})
    assert res.outputs["out.csv"] == "g,v\nb,1\n"


def test_non_numeric_by_is_bad_type():
    p = freightflow.Pipeline({"steps": [R, {"id": "t", "op": "top", "by": "g"}]}, Clock())
    assert [i.code for i in p.validate()] == ["BAD_TYPE"]
