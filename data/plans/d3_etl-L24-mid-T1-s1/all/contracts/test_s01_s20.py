"""Boundary tests s01_s20: core engine -> incremental runs and state."""
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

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


def validate(steps):
    return [(i.code, i.step) for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def reader(schema, col, path="a.csv"):
    return {"id": "r", "op": "read_csv", "path": path, "schema": schema, "incremental": {"column": col}}


W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def test_state_key_and_value():
    state = {}
    run([reader({"ts": "timestamp"}, "ts"), W], {"a.csv": "ts\n2024-01-01T03:00:00Z\n2024-01-01T01:00:00Z\n"}, state=state)
    assert state == {"watermark:r": "2024-01-01T03:00:00Z"}


def test_int_watermark_second_run():
    state = {}
    run([reader({"n": "int"}, "n"), W], {"a.csv": "n\n1\n5\n3\n"}, state=state)
    res = run([reader({"n": "int"}, "n"), W], {"a.csv": "n\n4\n6\n5\n"}, state=state)
    assert res.outputs["out.csv"] == "n\n6\n"
    assert rep(res)[0] == ("r", 3, 1, 1, 2, 0)
    assert state == {"watermark:r": "6"}


def test_state_unchanged_when_run_raises():
    state = {"watermark:r": "2"}
    steps = [reader({"n": "int"}, "n"), {"id": "r2", "op": "read_csv", "path": "missing.csv", "schema": {"n": "int"}}]
    with pytest.raises(sensorium.PipelineError):
        run(steps, {"a.csv": "n\n7\n"}, state=state)
    assert state == {"watermark:r": "2"}


def test_incremental_validation():
    assert validate([reader({"s": "str"}, "s")]) == [("BAD_TYPE", "r")]
    assert validate([reader({"s": "str"}, "zz")]) == [("UNKNOWN_COLUMN", "r")]
