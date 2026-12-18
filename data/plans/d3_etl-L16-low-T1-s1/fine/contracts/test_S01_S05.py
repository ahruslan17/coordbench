"""Boundary tests S01 (values, conditions, read_csv/write_csv) -> S05 (type formats)."""
import datetime
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402
from sensorium import values  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def run(steps, inputs, state=None, **top):
    d = {"steps": steps, "max_reject_ratio": 1.0}
    d.update(top)
    return sensorium.Pipeline(d, Clock(), state).run(inputs)


def codes(steps):
    return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def reader(schema):
    return {"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema}


def test_typespec_api():
    ts = values.normalize_typespec({"type": "decimal", "decimal_sep": ","})
    assert ts.base == "decimal" and ts.decimal_sep == ","
    assert values.parse_text("1,50", ts) == Decimal("1.50")
    assert str(values.parse_text("1,50", ts)) == "1.50"
    d = values.normalize_typespec({"type": "date", "format": "YYYYMMDD"})
    assert values.parse_text("20240307", d) == datetime.date(2024, 3, 7)
    assert values.format_value(datetime.date(2024, 3, 7), "date") == "2024-03-07"
    assert values.normalize_typespec("date").base == "date"


def test_timestamp_format_is_kolkata_local():
    res = run([reader({"t": {"type": "timestamp", "format": "DD.MM.YYYY HH:MM"}}), W],
              {"a.csv": "t\n07.03.2024 10:30\n"})
    assert res.outputs["out.csv"] == "t\n2024-03-07T05:00:00Z\n"


def test_bad_values_rejected():
    res = run([reader({"d": {"type": "date", "format": "YYYYMMDD"}}), W], {"a.csv": "d\n20240230\n2024-03-07\n\n"})
    assert res.outputs["out.csv"] == "d\n\n"
    assert [(x.line, x.code) for x in res.rejects] == [(2, "BAD_VALUE"), (3, "BAD_VALUE")]
    res = run([reader({"x": {"type": "decimal", "decimal_sep": ","}}), W], {"a.csv": "x\n1.50\n"})
    assert [x.code for x in res.rejects] == ["BAD_VALUE"]


def test_iso_date_and_filter_literal():
    f = {"id": "f", "op": "filter", "where": {"col": "d", "op": ">=", "value": "2024-03-01"}}
    res = run([reader({"d": "date"}), f, W], {"a.csv": "d\n2024-02-29\n2024-03-01\n"})
    assert res.outputs["out.csv"] == "d\n2024-03-01\n"


def test_bad_typespecs_are_bad_step():
    assert codes([reader({"x": {"type": "int", "format": "YYYY"}})]) == ["BAD_STEP"]
    assert codes([reader({"x": {"type": "decimal", "foo": 1}})]) == ["BAD_STEP"]
    assert codes([reader({"x": {"decimal_sep": ","}})]) == ["BAD_STEP"]
    f = {"id": "f", "op": "filter", "where": {"col": "d", "op": "==", "value": 20240301}}
    assert codes([reader({"d": "date"}), f]) == ["BAD_TYPE"]
