"""Boundary tests S02 (read_jsonl) -> S05 (type formats)."""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def run(steps, inputs, state=None, **top):
    d = {"steps": steps, "max_reject_ratio": 1.0}
    d.update(top)
    return sensorium.Pipeline(d, Clock(), state).run(inputs)


def test_jsonl_date_format_and_decimal_sep():
    schema = {"d": {"type": "date", "format": "DD.MM.YYYY"}, "x": {"type": "decimal", "decimal_sep": ","}}
    r = {"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": schema}
    res = run([r, W], {"a.jsonl": '{"d":"07.03.2024","x":"1,5"}\n{"d":null,"x":2.25}\n{"d":7,"x":1}\n'})
    assert res.outputs["out.csv"] == 'd,x\n2024-03-07,1.5\n,2.25\n'
    assert [(x.line, x.code) for x in res.rejects] == [(3, "BAD_VALUE")]


def test_jsonl_timestamp_format():
    r = {"id": "r", "op": "read_jsonl", "path": "a.jsonl",
         "schema": {"t": {"type": "timestamp", "format": "YYYY-MM-DD HH:MM:SS"}}}
    res = run([r, W], {"a.jsonl": '{"t":"2024-01-01 05:30:00"}\n'})
    assert res.outputs["out.csv"] == "t\n2024-01-01T00:00:00Z\n"
