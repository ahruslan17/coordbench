"""Boundary tests s02_s04: read_jsonl <-> glob resolution."""
import datetime

import pytest

import sensorium

UTC = datetime.timezone.utc


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)

    def now(self):
        return self._now


def run(steps, inputs, clock=None, state=None, **top):
    return sensorium.Pipeline({"steps": steps, **top}, clock or Clock(), state).run(inputs)


def report(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def rejects(res):
    return [(r.step, r.source, r.line, r.code) for r in res.rejects]


STEPS = [{"id": "r", "op": "read_jsonl", "path": "j/*.jsonl", "schema": {"id": "int"}},
         {"id": "w", "op": "write_csv", "path": "out.csv"}]


def test_jsonl_glob_order_and_per_file_lines():
    res = run(STEPS, {"j/2.jsonl": '\n{"id":3}\n{"id":"x"}\n', "j/1.jsonl": '{"id":1}\n{"id":2}\n'},
              max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == "id\n1\n2\n3\n"
    assert rejects(res) == [("r", "j/2.jsonl", 3, "BAD_VALUE")]
    assert report(res)[0] == ("r", 4, 3, 3, 0, 1)


def test_jsonl_glob_no_match():
    with pytest.raises(sensorium.PipelineError) as exc:
        run(STEPS, {"j/1.json": '{"id":1}\n'})
    assert [(i.code, i.step) for i in exc.value.issues] == [("MISSING_INPUT", "r")]
