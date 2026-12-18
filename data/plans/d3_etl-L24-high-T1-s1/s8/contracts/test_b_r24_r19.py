"""Boundary tests R24 (engine core) -> R19 (write_jsonl)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def test_columns_subset_local_time_and_pass_through():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"t": "timestamp", "s": "str", "i": "int"}},
             {"id": "w", "op": "write_jsonl", "path": "o.jsonl", "columns": ["i", "t"]},
             {"id": "w2", "op": "write_csv", "path": "o.csv", "input": "w"}]
    res = ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": "t,s,i\n2024-01-15T07:00:00,a,1\nNULL,b,\n"})
    assert res.outputs["o.jsonl"] == '{"i":1,"t":"2024-01-15T12:00:00Z"}\n{"i":null,"t":null}\n'
    assert res.outputs["o.csv"] == "t,s,i\n2024-01-15T12:00:00Z,a,1\n,b,\n"
    w = [x for x in res.report if x.step == "w"][0]
    assert (w.rows_in, w.rows_out, w.rows_used) == (2, 2, 2)


def test_unknown_column_is_validation_issue():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"i": "int"}},
             {"id": "w", "op": "write_jsonl", "path": "o.jsonl", "columns": ["zz"]}]
    assert [i.code for i in ff.Pipeline({"steps": steps}, Clock()).validate()] == ["UNKNOWN_COLUMN"]
