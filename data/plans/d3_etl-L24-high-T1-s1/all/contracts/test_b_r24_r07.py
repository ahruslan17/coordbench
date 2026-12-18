"""Boundary tests R24 (engine core) -> R07 (compute)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def run(columns, text, schema=None):
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema or {"a": "int", "b": "int"}},
             {"id": "c", "op": "compute", "columns": columns},
             {"id": "w", "op": "write_csv", "path": "o.csv"}]
    return ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": text})


def codes(columns):
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"a": "int", "s": "str"}},
             {"id": "c", "op": "compute", "columns": columns}]
    return [i.code for i in ff.Pipeline({"steps": steps}, Clock()).validate()]


def test_null_and_zero_division_and_replace_in_place():
    cols = {"a": {"op": "/", "args": [{"col": "a"}, {"col": "b"}]},
            "t": {"op": "concat", "args": [{"col": "b"}, {"lit": "-", "type": "str"}, {"col": "a"}]}}
    res = run(cols, "a,b\n1,0\n,2\n5,3\n")
    assert res.outputs["o.csv"] == "a,b,t\n,0,0-1\n,2,2-\n1.666667,3,3-5\n"
    assert res.rejects == []


def test_if_with_null_condition_takes_else_branch():
    cols = {"x": {"op": "if", "args": [{"col": "b", "op": ">", "value": 1},
                                       {"lit": 1, "type": "int"}, {"lit": 0, "type": "int"}]}}
    res = run(cols, "a,b\n1,2\n1,\n")
    assert res.outputs["o.csv"] == "a,b,x\n1,2,1\n1,,0\n"


def test_type_errors_found_at_validation():
    assert codes({"x": {"op": "+", "args": [{"col": "a"}, {"col": "s"}]}}) == ["BAD_TYPE"]
    assert codes({"x": {"op": "if", "args": [{"col": "a", "op": ">", "value": 1},
                                             {"col": "a"}, {"col": "s"}]}}) == ["BAD_TYPE"]
    assert codes({"x": {"col": "nope"}}) == ["UNKNOWN_COLUMN"]
