"""Boundary tests s01_s22: readers -> grace window."""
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


def validate(steps):
    return [(i.code, i.step) for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def steps(grace="12h", schema=None, incremental=True):
    r = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema or {"ts": "timestamp", "v": "int"}, "grace": grace}
    if incremental:
        r["incremental"] = {"column": "ts"}
    return [r, {"id": "w", "op": "write_csv", "path": "out.csv"}]


def test_hour_grace_lower_edge_exclusive():
    state = {}
    run(steps(), {"a.csv": "ts,v\n2024-05-14T12:00:00Z,1\n"}, state=state)
    text = ("ts,v\n2024-05-14T00:00:00Z,2\n2024-05-14T00:00:01Z,3\n"
            "2024-05-14T12:00:00Z,4\n2024-05-15T00:00:00Z,5\n")
    res = run(steps(), {"a.csv": text}, state=state)
    assert res.outputs["out.csv"] == (
        "ts,v\n2024-05-14T00:00:01Z,3\n2024-05-14T12:00:00Z,4\n2024-05-15T00:00:00Z,5\n")
    assert rep(res)[0] == ("r", 4, 3, 3, 1, 0)


def test_grace_validation():
    assert validate(steps(incremental=False)) == [("BAD_STEP", "r")]
    assert validate(steps(grace="1w")) == [("BAD_STEP", "r")]
    s = steps(schema={"ts": "int"})
    assert validate(s) == [("BAD_STEP", "r")]
