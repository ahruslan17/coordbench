"""Boundary tests s01_s09: core <-> compute expressions."""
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


def pipeline(schema, columns):
    return [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema},
            {"id": "c", "op": "compute", "columns": columns},
            {"id": "w", "op": "write_csv", "path": "out.csv"}]


def col(c):
    return {"col": c}


def lit(v, t):
    return {"lit": v, "type": t}


def test_replace_in_place_and_null_operand():
    steps = pipeline({"a": "int", "b": "int"},
                     {"a": {"op": "+", "args": [col("a"), lit(1, "int")]},
                      "n": {"op": "*", "args": [col("b"), lit(2, "int")]}})
    res = run(steps, {"a.csv": "a,b\n1,2\n5,\n"})
    assert res.outputs["out.csv"] == "a,b,n\n2,2,4\n6,,\n"


def test_division_by_zero_is_null_and_half_even():
    steps = pipeline({"a": "int", "b": "int"}, {"q": {"op": "/", "args": [col("a"), col("b")]}})
    res = run(steps, {"a.csv": "a,b\n1,0\n1,8\n3,8\n"})
    assert res.outputs["out.csv"] == "a,b,q\n1,0,\n1,8,0.12\n3,8,0.38\n"
    assert report(res)[1] == ("c", 3, 3, 3, 0, 0)


def test_decimal_with_int_scales():
    steps = pipeline({"d": "decimal"},
                     {"m": {"op": "*", "args": [col("d"), lit(3, "int")]},
                      "s": {"op": "-", "args": [col("d"), lit(1, "int")]}})
    res = run(steps, {"a.csv": "d\n1.50\n"})
    assert res.outputs["out.csv"] == "d,m,s\n1.50,4.50,0.50\n"


def test_concat_and_if_with_null_condition():
    steps = pipeline({"a": "int", "d": "decimal"},
                     {"t": {"op": "concat", "args": [col("d"), lit("-", "str"), col("a")]},
                      "size": {"op": "if", "args": [{"col": "a", "op": ">", "value": 1},
                                                    lit("big", "str"), lit("small", "str")]}})
    res = run(steps, {"a.csv": "a,d\n1,1.50\n2,\n,0.5\n"})
    assert res.outputs["out.csv"] == "a,d,t,size\n1,1.50,1.50-1,small\n2,,-2,big\n,0.5,0.5-,small\n"


def test_expression_type_errors_at_validation():
    def codes(columns):
        return [i.code for i in sensorium.Pipeline({"steps": pipeline({"a": "int", "s": "str"}, columns)},
                                                   Clock()).validate()]
    assert codes({"x": {"op": "+", "args": [col("s"), col("a")]}}) == ["BAD_TYPE"]
    assert codes({"x": {"op": "if", "args": [{"col": "a", "op": "==", "value": 1}, col("a"), col("s")]}}) == ["BAD_TYPE"]
    assert codes({"x": col("zz")}) == ["UNKNOWN_COLUMN"]
    assert codes({"x": {"foo": 1}}) == ["BAD_STEP"]
