"""Boundary tests S01 -> S02 (read_fixed on top of the core reader infrastructure)."""
import datetime

import freightflow
from freightflow.readers import ColumnSpec, RowReject, convert_value
from freightflow.registry import OPS

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def run(steps, inputs):
    return freightflow.Pipeline({"steps": steps, "max_reject_ratio": 1.0}, Clock()).run(inputs)


def counts(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


FIELDS = [
    {"name": "id", "start": 0, "width": 3, "type": "int"},
    {"name": "ts", "start": 3, "width": 19, "type": "timestamp"},
]


def test_read_fixed_is_registered_as_reader():
    assert OPS["read_fixed"].is_reader is True
    assert "path" in OPS["read_fixed"].required and "fields" in OPS["read_fixed"].required


def test_convert_value_contract():
    assert convert_value("id", ColumnSpec("int"), "12") == 12
    assert convert_value("id", ColumnSpec("int"), "") is None
    try:
        convert_value("id", ColumnSpec("int"), "1.0")
    except RowReject as exc:
        assert exc.code == "BAD_VALUE" and "id" in exc.detail
    else:
        raise AssertionError("RowReject expected")


def test_fixed_timestamp_new_york_and_rejects():
    text = "  12024-01-15T10:00:00\n  x2024-01-15T10:00:00\n  3\n" + "  4" + " " * 19 + "\n"
    steps = [
        {"id": "r", "op": "read_fixed", "path": "a.txt", "fields": FIELDS},
        {"id": "w", "op": "write_csv", "path": "out.csv"},
    ]
    res = run(steps, {"a.txt": text})
    # winter: New York is UTC-5; an all-space field is null
    assert res.outputs["out.csv"] == "id,ts\n1,2024-01-15T15:00:00Z\n4,\n"
    assert [(x.step, x.source, x.line, x.code) for x in res.rejects] == [
        ("r", "a.txt", 2, "BAD_VALUE"), ("r", "a.txt", 3, "BAD_ROW")]
    assert "id" in res.rejects[0].detail
    assert counts(res)[0] == ("r", 4, 2, 2, 0, 2)


def test_fixed_bad_fields_is_bad_step():
    steps = [{"id": "r", "op": "read_fixed", "path": "a.txt",
              "fields": [{"name": "id", "start": 0, "width": 0, "type": "int"}]}]
    issues = freightflow.Pipeline({"steps": steps}, Clock()).validate()
    assert [(i.code, i.step) for i in issues] == [("BAD_STEP", "r")]
