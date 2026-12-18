"""Boundary tests s01_s03: core engine -> read_fixed."""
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


def rep(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def rej(res):
    return [(r.step, r.source, r.line, r.code) for r in res.rejects]


FIELDS = [
    {"name": "id", "start": 0, "width": 3, "type": "int"},
    {"name": "code", "start": 3, "width": 3, "type": "str"},
]


def test_fixed_parse_reject_and_report():
    steps = [
        {"id": "r", "op": "read_fixed", "path": "a.txt", "fields": FIELDS},
        {"id": "w", "op": "write_csv", "path": "out.csv"},
    ]
    res = run(steps, {"a.txt": "  1ab \nxx2cd \n  3\n  4   \n"})
    assert res.outputs["out.csv"] == "id,code\n1,ab\n4,\n"
    assert rej(res) == [("r", "a.txt", 2, "BAD_VALUE"), ("r", "a.txt", 3, "BAD_ROW")]
    assert "id" in res.rejects[0].detail
    assert rep(res) == [("r", 4, 2, 2, 0, 2), ("w", 2, 2, 2, 0, 0)]


def test_fixed_strips_only_spaces_and_handles_crlf():
    steps = [
        {"id": "r", "op": "read_fixed", "path": "a.txt", "fields": [{"name": "c", "start": 0, "width": 3, "type": "str"}]},
        {"id": "w", "op": "write_csv", "path": "out.csv"},
    ]
    res = run(steps, {"a.txt": "\tx \r\n y \r\n"})
    assert res.outputs["out.csv"] == "c\n\tx\ny\n"


def test_fixed_bad_field_spec_is_bad_step():
    steps = [{"id": "r", "op": "read_fixed", "path": "a.txt", "fields": [{"name": "c", "start": 0, "type": "str"}]}]
    issues = sensorium.Pipeline({"steps": steps}, Clock()).validate()
    assert [(i.code, i.step) for i in issues] == [("BAD_STEP", "r")]
