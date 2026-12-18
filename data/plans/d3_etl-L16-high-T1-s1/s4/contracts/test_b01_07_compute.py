"""Boundary tests S01 -> S07 (compute op on the registry, conditions and values)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


def run(steps, inputs):
    return freightflow.Pipeline({"steps": steps}, Clock()).run(inputs)


def rep(res):
    return [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report]


R = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"a": "int", "b": "int"}}
W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def test_division_and_report():
    res = run([R, {"id": "c", "op": "compute", "columns": {"q": {"op": "/", "args": [{"col": "a"}, {"col": "b"}]}}}, W],
              {"a.csv": "a,b\n7,2\n1,0\n"})
    assert res.outputs["out.csv"] == "a,b,q\n7,2,3.5000\n1,0,\n"
    assert rep(res)[1] == ("c", 2, 2, 2, 0, 0)


def test_if_uses_conditions():
    expr = {"op": "if", "args": [{"col": "a", "op": ">", "value": 1},
                                 {"lit": "big", "type": "str"}, {"lit": "small", "type": "str"}]}
    res = run([R, {"id": "c", "op": "compute", "columns": {"k": expr}}, W], {"a.csv": "a,b\n2,0\n1,0\n,0\n"})
    assert res.outputs["out.csv"] == "a,b,k\n2,0,big\n1,0,small\n,0,small\n"


def test_null_operand_gives_null():
    res = run([R, {"id": "c", "op": "compute", "columns": {"s": {"op": "+", "args": [{"col": "a"}, {"col": "b"}]}}}, W],
              {"a.csv": "a,b\n,1\n"})
    assert res.outputs["out.csv"] == "a,b,s\n,1,\n"


def test_validation_issues():
    bad_col = freightflow.Pipeline({"steps": [R, {"id": "c", "op": "compute",
                                                  "columns": {"x": {"col": "zz"}}}]}, Clock())
    assert [i.code for i in bad_col.validate()] == ["UNKNOWN_COLUMN"]
    bad_if = freightflow.Pipeline({"steps": [R, {"id": "c", "op": "compute", "columns": {"x": {
        "op": "if", "args": [{"col": "a", "op": ">", "value": 1}, {"col": "a"}, {"lit": "s", "type": "str"}]}}}]}, Clock())
    assert [i.code for i in bad_if.validate()] == ["BAD_TYPE"]
