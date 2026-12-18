"""Boundary tests R24 (engine core) -> R01 (read_jsonl)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def run(schema, text):
    steps = [{"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": schema},
             {"id": "w", "op": "write_csv", "path": "o.csv"}]
    return ff.Pipeline({"steps": steps}, Clock()).run({"a.jsonl": text})


def rep(res):
    return [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report]


def test_rejects_carry_physical_line_and_codes():
    text = '{"i":1}\n\n{"i":"x"}\nnot json\n{"i":2.5}\n{"i":3}\n'
    res = run({"i": "int"}, text)
    assert res.outputs["o.csv"] == "i\n1\n3\n"
    assert [(x.step, x.source, x.line, x.code) for x in res.rejects] == [
        ("r", "a.jsonl", 3, "BAD_VALUE"), ("r", "a.jsonl", 4, "BAD_ROW"), ("r", "a.jsonl", 5, "BAD_VALUE")]
    assert "i" in res.rejects[0].detail
    assert rep(res)[0] == ("r", 5, 2, 2, 0, 3)


def test_timestamps_and_nulls_follow_global_rules():
    text = '{"t":"2024-07-01T10:00:00","d":null}\n{"t":"2024-01-01T00:00:00+01:00","d":"2.50"}\n'
    res = run({"t": "timestamp", "d": "decimal"}, text)
    assert res.outputs["o.csv"] == "t,d\n2024-07-01T14:00:00Z,\n2023-12-31T23:00:00Z,2.50\n"


def test_core_filter_sees_typed_jsonl_values():
    steps = [{"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"a.b": "int"}},
             {"id": "f", "op": "filter", "where": {"col": "a.b", "op": ">=", "value": 2}},
             {"id": "w", "op": "write_csv", "path": "o.csv"}]
    res = ff.Pipeline({"steps": steps}, Clock()).run({"a.jsonl": '{"a":{"b":1}}\n{"a":{"b":2}}\n{"a":{}}\n'})
    assert res.outputs["o.csv"] == "a.b\n2\n"
    assert rep(res)[1] == ("f", 3, 1, 1, 2, 0)
