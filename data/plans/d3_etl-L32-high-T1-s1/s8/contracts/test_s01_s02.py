"""Boundary tests s01_s02: core reader pipeline <-> read_jsonl."""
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


def rejects(res):
    return [(r.step, r.source, r.line, r.code) for r in res.rejects]


def test_jsonl_timestamps_converted_to_utc():
    steps = [{"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"t": "timestamp"}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.jsonl": '{"t":"2024-01-15T10:00:00"}\n{"t":"2024-01-15T10:00:00+01:00"}\n'})
    assert res.outputs["out.csv"] == "t\n2024-01-15T15:00:00Z\n2024-01-15T09:00:00Z\n"


def test_jsonl_wrong_json_type_is_bad_value_with_column_in_detail():
    steps = [{"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"id": "int", "s": "str"}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.jsonl": '{"id":"1","s":"a"}\n{"id":2,"s":3}\n{"id":true,"s":"b"}\n{"id":3,"s":"c"}\n'},
              max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == "id,s\n3,c\n"
    assert rejects(res) == [("r", "a.jsonl", 1, "BAD_VALUE"), ("r", "a.jsonl", 2, "BAD_VALUE"),
                            ("r", "a.jsonl", 3, "BAD_VALUE")]
    assert "id" in res.rejects[0].detail
    assert "s" in res.rejects[1].detail
    assert report(res)[0] == ("r", 4, 1, 1, 0, 3)


def test_jsonl_invalid_json_and_non_object_are_bad_row_blank_lines_not_counted():
    steps = [{"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"id": "int"}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.jsonl": '{"id":1}\n   \n{bad\n[1]\n'}, max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == "id\n1\n"
    assert rejects(res) == [("r", "a.jsonl", 3, "BAD_ROW"), ("r", "a.jsonl", 4, "BAD_ROW")]
    assert report(res)[0] == ("r", 3, 1, 1, 0, 2)


def test_jsonl_bytes_with_invalid_utf8_is_bad_row():
    steps = [{"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"s": "str"}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.jsonl": b'{"s":"x"}\n{"s":"\xff"}\n'}, max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == "s\nx\n"
    assert rejects(res) == [("r", "a.jsonl", 2, "BAD_ROW")]


def test_jsonl_decimal_from_integer_and_numeric_string():
    steps = [{"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"d": "decimal"}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.jsonl": '{"d":2}\n{"d":"3.25"}\n{"d":null}\n'})
    assert res.outputs["out.csv"] == "d\n2\n3.25\n\n"


def test_jsonl_unknown_parameter_is_bad_step():
    definition = {"steps": [{"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"d": "int"}, "bogus": 1}]}
    assert [i.code for i in sensorium.Pipeline(definition, Clock()).validate()] == ["BAD_STEP"]
