"""Boundary tests s01_s05: core types -> type formats and date."""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    def now(self):
        return self._now


def run(steps, inputs, clock=None, state=None):
    return sensorium.Pipeline({"steps": steps}, clock or Clock(), state).run(inputs)


def rej(res):
    return [(r.step, r.source, r.line, r.code) for r in res.rejects]


def one_col(entry, text, extra=()):
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"d": entry}}, *extra,
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    return run(steps, {"a.csv": text})


def test_decimal_sep_comma_only():
    res = one_col({"type": "decimal", "decimal_sep": ","}, 'd\n"1,50"\n1.50\n')
    assert res.outputs["out.csv"] == "d\n1.50\n"
    assert rej(res) == [("r", "a.csv", 3, "BAD_VALUE")]


def test_date_formats_and_impossible_date():
    res = one_col({"type": "date", "format": "DD.MM.YYYY"}, "d\n07.03.2024\n31.02.2024\n")
    assert res.outputs["out.csv"] == "d\n2024-03-07\n"
    assert rej(res) == [("r", "a.csv", 3, "BAD_VALUE")]
    assert "d" in res.rejects[0].detail


def test_plain_date_and_filter_literal():
    flt = {"id": "f", "op": "filter", "where": {"col": "d", "op": ">", "value": "2024-03-01"}}
    res = one_col("date", "d\n2024-02-29\n2024-03-07\n", extra=(flt,))
    assert res.outputs["out.csv"] == "d\n2024-03-07\n"


def test_timestamp_with_format_is_utc_and_minutes_code():
    res = one_col({"type": "timestamp", "format": "YYYY/MM/DD HH:MM:SS"}, "d\n2024/05/17 13:47:29\n")
    assert res.outputs["out.csv"] == "d\n2024-05-17T13:47:29Z\n"


def test_bad_type_entries_are_bad_step():
    for entry in ({"type": "date", "format": "QQ"}, {"type": "money"}, {"type": "int", "decimal_sep": ","}):
        steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"d": entry}}]
        issues = sensorium.Pipeline({"steps": steps}, Clock()).validate()
        assert [(i.code, i.step) for i in issues] == [("BAD_STEP", "r")], entry
