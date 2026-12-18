"""Boundary tests s05_s16: type formats -> CSV output options."""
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


def test_date_format_applies_to_date_not_timestamp():
    steps = [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"d": "date", "t": "timestamp"}},
        {"id": "w", "op": "write_csv", "path": "out.csv", "date_format": "DD/MM/YYYY"},
    ]
    res = run(steps, {"a.csv": "d,t\n2024-03-07,2024-03-07T01:02:03Z\n"})
    assert res.outputs["out.csv"] == "d,t\n07/03/2024,2024-03-07T01:02:03Z\n"


def test_read_decimal_sep_does_not_leak_into_writer():
    steps = [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"x": {"type": "decimal", "decimal_sep": ","}}},
        {"id": "w", "op": "write_csv", "path": "out.csv"},
    ]
    res = run(steps, {"a.csv": 'x\n"1,5"\n'})
    assert res.outputs["out.csv"] == "x\n1.5\n"


def test_invalid_date_format():
    steps = [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"d": "date"}},
        {"id": "w", "op": "write_csv", "path": "out.csv", "date_format": "QQ"},
    ]
    assert validate(steps) == [("BAD_STEP", "w")]
