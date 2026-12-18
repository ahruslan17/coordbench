"""Boundary tests s04_s08: glob paths -> primary keys across files."""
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


W = {"id": "w", "op": "write_csv", "path": "out.csv"}
INPUTS = {"g/b.csv": "id,name\n1,b\n2,c\n", "g/a.csv": "id,name\n1,a\n"}


def test_duplicates_detected_across_files():
    r = {"id": "r", "op": "read_csv", "path": "g/*.csv", "schema": {"id": "int", "name": "str"}, "key": ["id"]}
    res = run([r, W], INPUTS)
    assert res.outputs["out.csv"] == "id,name\n1,a\n2,c\n"
    assert rej(res) == [("r", "g/b.csv", 2, "DUPLICATE_KEY")]
    assert rep(res)[0] == ("r", 3, 2, 2, 0, 1)


def test_last_across_files():
    r = {"id": "r", "op": "read_csv", "path": "g/*.csv", "schema": {"id": "int", "name": "str"},
         "key": ["id"], "on_duplicate": "last"}
    res = run([r, W], INPUTS)
    assert res.outputs["out.csv"] == "id,name\n1,b\n2,c\n"
    assert rep(res)[0] == ("r", 3, 2, 2, 1, 0)
