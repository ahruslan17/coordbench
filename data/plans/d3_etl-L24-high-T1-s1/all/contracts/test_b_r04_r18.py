"""Boundary tests R04 (date type / formats) -> R18 (date_format on output)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def test_date_format_round_trip_and_timestamp_untouched():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv",
              "schema": {"d": {"type": "date", "format": "DD.MM.YYYY"}, "t": "timestamp"}},
             {"id": "w", "op": "write_csv", "path": "o.csv", "date_format": "MM/DD/YYYY", "decimal_sep": ","}]
    res = ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": "d,t\n07.03.2024,2024-03-07T10:00:00Z\n,\n"})
    assert res.outputs["o.csv"] == "d,t\n03/07/2024,2024-03-07T10:00:00Z\n,\n"


def test_default_date_format_is_iso():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"d": "date"}},
             {"id": "w", "op": "write_csv", "path": "o.csv"}]
    assert ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": "d\n2024-12-31\n"}).outputs["o.csv"] == "d\n2024-12-31\n"
