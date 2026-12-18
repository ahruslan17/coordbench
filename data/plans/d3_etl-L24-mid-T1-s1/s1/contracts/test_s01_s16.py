"""Boundary tests s01_s16: write_csv -> output options."""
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


def validate(steps):
    return [(i.code, i.step) for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def pipeline(schema, **opts):
    return [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema},
        {"id": "w", "op": "write_csv", "path": "out.csv", **opts},
    ]


def test_minimal_quoting_of_decimal_with_comma():
    res = run(pipeline({"x": "decimal", "s": "str"}, decimal_sep=","), {"a.csv": "x,s\n1.50,a\n"})
    assert res.outputs["out.csv"] == 'x,s\n"1,50",a\n'


def test_quote_all_quotes_null_string():
    res = run(pipeline({"id": "int", "s": "str"}, quoting="all", null="NA"), {"a.csv": "id,s\n1,\n"})
    assert res.outputs["out.csv"] == '"id","s"\n"1","NA"\n'


def test_tab_delimiter_quotes_tab_in_field():
    res = run(pipeline({"id": "int", "s": "str"}, delimiter="\t"), {"a.csv": 'id,s\n1,"a\tb"\n'})
    assert res.outputs["out.csv"] == 'id\ts\n1\t"a\tb"\n'


def test_empty_stream_header_uses_options():
    res = run(pipeline({"id": "int", "s": "str"}, quoting="all", delimiter=";"), {"a.csv": "id,s\n"})
    assert res.outputs["out.csv"] == '"id";"s"\n'


def test_option_validation():
    assert validate(pipeline({"id": "int"}, delimiter=":")) == [("BAD_STEP", "w")]
    assert validate(pipeline({"id": "int"}, quoting="none")) == [("BAD_STEP", "w")]
