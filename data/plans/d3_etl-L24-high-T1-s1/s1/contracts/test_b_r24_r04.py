"""Boundary tests R24 (engine core) -> R04 (type formats)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def run(schema, text):
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema},
             {"id": "w", "op": "write_csv", "path": "o.csv"}]
    return ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": text})


def test_formatted_timestamp_is_new_york_local_converted_to_utc():
    res = run({"t": {"type": "timestamp", "format": "DD.MM.YYYY HH:MM"}}, "t\n07.03.2024 10:30\n01.07.2024 10:30\n")
    assert res.outputs["o.csv"] == "t\n2024-03-07T15:30:00Z\n2024-07-01T14:30:00Z\n"


def test_bad_date_is_bad_value_and_null_date_is_null():
    res = run({"d": {"type": "date", "format": "DD.MM.YYYY"}}, "d\n31.02.2024\n\n07.03.2024\n")
    assert res.outputs["o.csv"] == "d\n\n2024-03-07\n"
    assert [(x.line, x.code) for x in res.rejects] == [(2, "BAD_VALUE")]
    assert "d" in res.rejects[0].detail


def test_bad_type_entry_is_bad_step():
    p = ff.Pipeline({"steps": [{"id": "r", "op": "read_csv", "path": "a.csv",
                                "schema": {"d": {"type": "nope"}}}]}, Clock())
    assert [i.code for i in p.validate()] == ["BAD_STEP"]


def test_decimal_sep_value_flows_as_plain_decimal_into_core_filter():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv",
              "schema": {"d": {"type": "decimal", "decimal_sep": ","}}},
             {"id": "f", "op": "filter", "where": {"col": "d", "op": ">", "value": "1.25"}},
             {"id": "w", "op": "write_csv", "path": "o.csv"}]
    res = ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": 'd\n"1,50"\n"1,00"\n'})
    assert res.outputs["o.csv"] == "d\n1.50\n"
