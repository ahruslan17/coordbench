"""Boundary tests S01 -> S14 (write_csv options)."""
import datetime

import freightflow
from freightflow.csvio import format_csv_line

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def write(text, **opts):
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"d": "decimal", "s": "str", "t": "timestamp"}},
             dict({"id": "w", "op": "write_csv", "path": "out.csv"}, **opts)]
    return freightflow.Pipeline({"steps": steps}, Clock()).run({"a.csv": text}).outputs["out.csv"]


TEXT = 'd,s,t\n1.50,"x,y",2024-01-01T00:00:00+01:00\n,,\n'


def test_format_csv_line():
    assert format_csv_line(["a", "b;c", 'q"'], ";") == 'a;"b;c";"q"""\n'
    assert format_csv_line(["a", ""], ",", True) == '"a",""\n'


def test_defaults_unchanged():
    assert write(TEXT) == 'd,s,t\n1.50,"x,y",2023-12-31T23:00:00Z\n,,\n'


def test_decimal_sep_triggers_minimal_quoting():
    assert write(TEXT, decimal_sep=",") == 'd,s,t\n"1,50","x,y",2023-12-31T23:00:00Z\n,,\n'


def test_all_quoting_null_and_timestamp_untouched_by_date_format():
    out = write(TEXT, quoting="all", delimiter="\t", null="\\N", date_format="DD.MM.YYYY")
    assert out == '"d"\t"s"\t"t"\n"1.50"\t"x,y"\t"2023-12-31T23:00:00Z"\n"\\N"\t"\\N"\t"\\N"\n'


def test_invalid_option():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"d": "decimal"}},
             {"id": "w", "op": "write_csv", "path": "out.csv", "quoting": "some"}]
    issues = freightflow.Pipeline({"steps": steps}, Clock()).validate()
    assert [(i.code, i.step) for i in issues] == [("BAD_STEP", "w")]
