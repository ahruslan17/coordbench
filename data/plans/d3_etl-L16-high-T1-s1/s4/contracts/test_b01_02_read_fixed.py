"""Boundary tests S01 -> S02 (read_fixed plugs into the registry, parse_row and finish_reader)."""
import datetime
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402
from freightflow import registry  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


FIELDS = [{"name": "id", "start": 0, "width": 3, "type": "int"},
          {"name": "code", "start": 3, "width": 3, "type": "str"}]


def run(steps, inputs, state=None):
    return freightflow.Pipeline({"steps": steps}, Clock(), state).run(inputs)


def rep(res):
    return [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report]


def test_registered_as_reader():
    spec = registry.get("read_fixed")
    assert spec is not None and spec.is_reader


def test_rows_and_report():
    res = run([{"id": "r", "op": "read_fixed", "path": "a.txt", "fields": FIELDS},
               {"id": "w", "op": "write_csv", "path": "out.csv"}], {"a.txt": "  1ab \n  2cd \n"})
    assert res.outputs["out.csv"] == "id,code\n1,ab\n2,cd\n"
    assert rep(res) == [("r", 2, 2, 2, 0, 0), ("w", 2, 2, 2, 0, 0)]


def test_bad_value_goes_through_parse_row():
    res = run([{"id": "r", "op": "read_fixed", "path": "a.txt", "fields": FIELDS}],
              {"a.txt": "  xab \n  2cd \n"})
    assert [(x.step, x.source, x.line, x.code) for x in res.rejects] == [("r", "a.txt", 1, "BAD_VALUE")]
    assert "id" in res.rejects[0].detail
    assert rep(res) == [("r", 2, 1, 1, 0, 1)]


def test_short_line_bad_row():
    res = run([{"id": "r", "op": "read_fixed", "path": "a.txt", "fields": FIELDS}],
              {"a.txt": "  1ab \n  2c\n"})
    assert [(x.line, x.code) for x in res.rejects] == [(2, "BAD_ROW")]


def test_missing_input():
    with pytest.raises(freightflow.PipelineError) as e:
        run([{"id": "r", "op": "read_fixed", "path": "a.txt", "fields": FIELDS}], {})
    assert [(i.code, i.step) for i in e.value.issues] == [("MISSING_INPUT", "r")]


def test_bad_fields_is_bad_step():
    p = freightflow.Pipeline({"steps": [{"id": "r", "op": "read_fixed", "path": "a.txt", "fields": "x"}]}, Clock())
    assert [i.code for i in p.validate()] == ["BAD_STEP"]
