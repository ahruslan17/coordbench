"""Boundary tests s20_s22: incremental watermark -> grace window."""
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


def steps(schema, grace="1d"):
    return [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema,
         "incremental": {"column": "ts"}, "grace": grace},
        {"id": "w", "op": "write_csv", "path": "out.csv"},
    ]


def test_watermark_never_moves_back():
    state = {}
    s = steps({"ts": "timestamp"})
    run(s, {"a.csv": "ts\n2024-05-14T12:00:00Z\n"}, state=state)
    late = {"a.csv": "ts\n2024-05-14T06:00:00Z\n"}
    res = run(s, late, state=state)
    assert res.outputs["out.csv"] == "ts\n2024-05-14T06:00:00Z\n"
    assert state == {"watermark:r": "2024-05-14T12:00:00Z"}
    res = run(s, late, state=state)
    assert rep(res)[0] == ("r", 1, 1, 1, 0, 0)


def test_date_column_grace():
    state = {}
    s = steps({"ts": "date"})
    run(s, {"a.csv": "ts\n2024-05-14\n"}, state=state)
    res = run(s, {"a.csv": "ts\n2024-05-13\n2024-05-14\n"}, state=state)
    assert res.outputs["out.csv"] == "ts\n2024-05-14\n"
    assert rep(res)[0] == ("r", 2, 1, 1, 1, 0)
