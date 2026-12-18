"""Boundary tests S01 -> S05 (allowed values through the reader helpers)."""
import datetime

import freightflow
from freightflow.readers import ColumnSpec, RowReject, convert_value, normalize_schema

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def pipeline(steps):
    return freightflow.Pipeline({"steps": steps, "max_reject_ratio": 1.0}, Clock())


def test_normalize_schema_and_convert_value():
    specs, issues = normalize_schema({"s": {"type": "str", "allowed": ["Gold", "gold"], "ignore_case": True}, "n": "int"})
    assert issues == []
    assert specs["s"] == ColumnSpec("str", ["Gold", "gold"], True)
    assert specs["n"].type == "int"
    assert convert_value("s", specs["s"], "gOLD") == "Gold"
    assert convert_value("s", specs["s"], "") is None
    try:
        convert_value("s", specs["s"], "silver")
    except RowReject as exc:
        assert exc.code == "NOT_ALLOWED" and "s" in exc.detail
    else:
        raise AssertionError("RowReject expected")


def test_csv_first_failing_column_decides():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv",
              "schema": {"s": {"type": "str", "allowed": ["a"]}, "n": "int"}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = pipeline(steps).run({"a.csv": "s,n\nb,x\na,x\n,1\nA,1\n"})
    assert res.outputs["out.csv"] == "s,n\n,1\n"
    assert [(x.line, x.code) for x in res.rejects] == [(2, "NOT_ALLOWED"), (3, "BAD_VALUE"), (5, "NOT_ALLOWED")]
    r = res.report[0]
    assert r.rows_in == r.rows_used + r.filtered + r.rejected == 4


def test_jsonl_allowed():
    steps = [{"id": "r", "op": "read_jsonl", "path": "a.jsonl",
              "schema": {"s": {"type": "str", "allowed": ["x"]}}}]
    res = pipeline(steps).run({"a.jsonl": '{"s":"x"}\n{"s":"y"}\n'})
    assert [(x.line, x.code) for x in res.rejects] == [(2, "NOT_ALLOWED")]


def test_schema_entry_issues():
    bad_type = pipeline([{"id": "r", "op": "read_csv", "path": "a.csv",
                          "schema": {"n": {"type": "int", "allowed": ["1"]}}}]).validate()
    assert [(i.code, i.step) for i in bad_type] == [("BAD_TYPE", "r")]
    bad_step = pipeline([{"id": "r", "op": "read_csv", "path": "a.csv",
                          "schema": {"s": {"type": "str", "allowed": "a"}}}]).validate()
    assert [(i.code, i.step) for i in bad_step] == [("BAD_STEP", "r")]
