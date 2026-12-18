"""Boundary tests S03 -> S07 (compute over date/formatted columns)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


R = {"id": "r", "op": "read_csv", "path": "a.csv",
     "schema": {"d": {"type": "date", "format": "MM/DD/YYYY"}, "s": "str"}}
W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def run(steps, inputs):
    return freightflow.Pipeline({"steps": steps}, Clock()).run(inputs)


def test_concat_formats_date_canonically():
    expr = {"op": "concat", "args": [{"col": "d"}, {"lit": "-", "type": "str"}, {"col": "s"}]}
    res = run([R, {"id": "c", "op": "compute", "columns": {"c": expr}}, W], {"a.csv": "d,s\n03/07/2024,x\n"})
    assert res.outputs["out.csv"] == "d,s,c\n2024-03-07,x,2024-03-07-x\n"


def test_replace_in_place_changes_type():
    res = run([R, {"id": "c", "op": "compute", "columns": {"d": {"op": "concat", "args": [{"col": "s"}]}}}, W],
              {"a.csv": "d,s\n03/07/2024,x\n"})
    assert res.outputs["out.csv"] == "d,s\nx,x\n"


def test_arithmetic_on_date_is_bad_type():
    p = freightflow.Pipeline({"steps": [R, {"id": "c", "op": "compute", "columns": {
        "x": {"op": "+", "args": [{"col": "d"}, {"lit": 1, "type": "int"}]}}}]}, Clock())
    assert [i.code for i in p.validate()] == ["BAD_TYPE"]
