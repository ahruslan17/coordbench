"""Boundary tests s04_s06: glob paths -> schema evolution (per file)."""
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


def test_extra_column_error_is_per_file():
    r = {"id": "r", "op": "read_csv", "path": "g/*.csv", "schema": {"id": "int"}, "on_extra": "error"}
    res = run([r, W], {"g/a.csv": "id,extra\n1,z\n", "g/b.csv": "id\n2\n"})
    assert res.outputs["out.csv"] == "id\n2\n"
    assert rej(res) == [("r", "g/a.csv", 2, "EXTRA_COLUMN")]
    assert rep(res)[0] == ("r", 2, 1, 1, 0, 1)


def test_defaults_are_per_file():
    r = {"id": "r", "op": "read_csv", "path": "g/*.csv", "schema": {"id": "int", "name": "str"},
         "defaults": {"name": "x"}}
    res = run([r, W], {"g/b.csv": "id\n2\n", "g/a.csv": "id,name\n1,a\n"})
    assert res.outputs["out.csv"] == "id,name\n1,a\n2,x\n"
