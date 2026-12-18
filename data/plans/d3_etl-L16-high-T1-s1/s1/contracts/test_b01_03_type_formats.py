"""Boundary tests S01 -> S03 (type formats inside the value model)."""
import datetime
import pathlib
import sys
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402
from freightflow import values  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


def run(steps, inputs):
    return freightflow.Pipeline({"steps": steps}, Clock()).run(inputs)


def test_values_api_date_format():
    spec = values.type_spec({"type": "date", "format": "MM/DD/YYYY"})
    assert spec.name == "date"
    assert values.parse_value("03/07/2024", spec) == datetime.date(2024, 3, 7)
    assert values.parse_value("", spec) is None
    assert values.format_value(datetime.date(2024, 3, 7), "date") == "2024-03-07"


def test_values_api_decimal_sep_keeps_scale():
    spec = values.type_spec({"type": "decimal", "decimal_sep": ","})
    d = values.parse_value("1,50", spec)
    assert d == Decimal("1.50") and values.format_value(d, "decimal") == "1.50"


def test_formatted_timestamp_is_utc():
    res = run([{"id": "r", "op": "read_csv", "path": "a.csv",
                "schema": {"t": {"type": "timestamp", "format": "YYYY/MM/DD HH:MM:SS"}}},
               {"id": "w", "op": "write_csv", "path": "out.csv"}], {"a.csv": "t\n2024/05/17 13:47:29\n"})
    assert res.outputs["out.csv"] == "t\n2024-05-17T13:47:29Z\n"


def test_bad_formatted_value_is_reject():
    res = run([{"id": "r", "op": "read_csv", "path": "a.csv",
                "schema": {"d": {"type": "date", "format": "MM/DD/YYYY"}}},
               {"id": "w", "op": "write_csv", "path": "out.csv"}], {"a.csv": "d\n13/40/2024\n03/07/2024\n"})
    assert res.outputs["out.csv"] == "d\n2024-03-07\n"
    assert [(x.line, x.code) for x in res.rejects] == [(2, "BAD_VALUE")]
    assert "d" in res.rejects[0].detail


def test_unknown_type_is_bad_step():
    p = freightflow.Pipeline({"steps": [{"id": "r", "op": "read_csv", "path": "a.csv",
                                         "schema": {"d": {"type": "float"}}}]}, Clock())
    assert [i.code for i in p.validate()] == ["BAD_STEP"]
