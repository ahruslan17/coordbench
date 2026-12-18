"""Boundary tests s02_s04: read_jsonl -> glob paths."""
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
    {"id": "r", "op": "read_jsonl", "path": "j/*.jsonl", "schema": {"v": "int"}},
    {"id": "w", "op": "write_csv", "path": "out.csv"},
]


def test_jsonl_glob_order_and_sources():
    inputs = {"j/2.jsonl": '{"v":2}\n', "j/10.jsonl": '{"v":10}\n\nbad\n'}
    res = run(STEPS, inputs)
    assert res.outputs["out.csv"] == "v\n10\n2\n"
    assert rej(res) == [("r", "j/10.jsonl", 3, "BAD_ROW")]
    assert rep(res)[0] == ("r", 3, 2, 2, 0, 1)


def test_jsonl_glob_without_match():
    with pytest.raises(sensorium.PipelineError) as exc:
        run(STEPS, {"k/1.jsonl": '{"v":1}\n'})
    assert [(i.code, i.step) for i in exc.value.issues] == [("MISSING_INPUT", "r")]
