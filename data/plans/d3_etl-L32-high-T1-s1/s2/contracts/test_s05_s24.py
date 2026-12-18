"""Boundary tests s05_s24: date/format codes <-> write_csv options."""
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


def test_date_format_decimal_sep_and_utc_timestamps():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"d": "date", "x": "decimal", "t": "timestamp"}},
             {"id": "w", "op": "write_csv", "path": "out.csv", "date_format": "DD/MM/YYYY", "decimal_sep": ","}]
    res = run(steps, {"a.csv": "d,x,t\n2024-03-07,1.50,2024-01-01T00:00:00+01:00\n"})
    assert res.outputs["out.csv"] == 'd,x,t\n07/03/2024,"1,50",2023-12-31T23:00:00Z\n'


def test_tab_delimiter_quote_all_and_null_string():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"a": "int", "s": "str"}},
             {"id": "w", "op": "write_csv", "path": "out.csv", "delimiter": "\t", "quoting": "all", "null": "N"}]
    res = run(steps, {"a.csv": "a,s\n1,\n"})
    assert res.outputs["out.csv"] == '"a"\t"s"\n"1"\t"N"\n'


def test_formatted_date_input_written_with_default_iso():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"d": {"type": "date", "format": "MM/DD/YYYY"}}},
             {"id": "w", "op": "write_csv", "path": "out.csv", "date_format": "YYYY-MM-DD"}]
    res = run(steps, {"a.csv": "d\n12/31/2024\n"})
    assert res.outputs["out.csv"] == "d\n2024-12-31\n"


def test_invalid_options_are_bad_step():
    def codes(**opts):
        steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"a": "int"}},
                 {"id": "w", "op": "write_csv", "path": "out.csv", **opts}]
        return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]
    assert codes(quoting="some") == ["BAD_STEP"]
    assert codes(delimiter=":") == ["BAD_STEP"]
