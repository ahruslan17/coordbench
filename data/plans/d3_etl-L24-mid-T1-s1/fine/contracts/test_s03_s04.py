"""Boundary tests s03_s04: read_fixed -> glob paths."""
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


def rej(res):
    return [(r.step, r.source, r.line, r.code) for r in res.rejects]


STEPS = [
    {"id": "r", "op": "read_fixed", "path": "f/*.txt", "fields": [{"name": "v", "start": 0, "width": 2, "type": "int"}]},
    {"id": "w", "op": "write_csv", "path": "out.csv"},
]


def test_fixed_glob_concatenates_in_path_order():
    res = run(STEPS, {"f/b.txt": " 2\n", "f/a.txt": " 1\nzz\n", "g/c.txt": " 3\n"})
    assert res.outputs["out.csv"] == "v\n1\n2\n"
    assert rej(res) == [("r", "f/a.txt", 2, "BAD_VALUE")]
    assert rep(res)[0] == ("r", 3, 2, 2, 0, 1)


def test_fixed_glob_without_match():
    with pytest.raises(sensorium.PipelineError) as exc:
        run(STEPS, {"g/c.txt": " 3\n"})
    assert [i.code for i in exc.value.issues] == ["MISSING_INPUT"]
