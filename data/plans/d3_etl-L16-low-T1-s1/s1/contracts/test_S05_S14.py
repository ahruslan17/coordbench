"""Boundary tests S05 (value formatting incl. dates) -> S14 (write_csv options)."""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


R = {"id": "r", "op": "read_csv", "path": "a.csv",
     "schema": {"d": {"type": "date", "format": "YYYYMMDD"}, "x": "decimal", "t": "timestamp"}}
DATA = {"a.csv": "d,x,t\n20240307,1.50,2024-01-01T05:30:00\n,,\n"}


def write(**opts):
    w = {"id": "w", "op": "write_csv", "path": "out.csv"}
    w.update(opts)
    return sensorium.Pipeline({"steps": [R, w]}, Clock()).run(DATA).outputs["out.csv"]


def codes(**opts):
    w = {"id": "w", "op": "write_csv", "path": "out.csv"}
    w.update(opts)
    return [i.code for i in sensorium.Pipeline({"steps": [R, w]}, Clock()).validate()]


def test_date_format_applies_to_dates_only():
    assert write(date_format="DD.MM.YYYY") == "d,x,t\n07.03.2024,1.50,2024-01-01T00:00:00Z\n,,\n"


def test_decimal_sep_equal_to_delimiter_is_quoted():
    assert write(decimal_sep=",") == 'd,x,t\n2024-03-07,"1,50",2024-01-01T00:00:00Z\n,,\n'


def test_quoting_all_quotes_null_string_and_tab_delimiter():
    assert write(quoting="all", null="-") == '"d","x","t"\n"2024-03-07","1.50","2024-01-01T00:00:00Z"\n"-","-","-"\n'
    assert write(delimiter="\t") == "d\tx\tt\n2024-03-07\t1.50\t2024-01-01T00:00:00Z\n\t\t\n"


def test_bad_options():
    assert codes(quoting="some") == ["BAD_STEP"]
    assert codes(delimiter="::") == ["BAD_STEP"]
    assert codes(null="NULL", decimal_sep=",", date_format="YYYY/MM/DD") == []
