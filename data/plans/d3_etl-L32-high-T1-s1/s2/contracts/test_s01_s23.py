"""Boundary tests s01_s23: engine rejects <-> quality report."""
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


def test_quality_has_every_step_and_totals_match():
    steps = [{"id": "a", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}},
             {"id": "f", "op": "filter", "where": {"col": "id", "op": ">", "value": 1}},
             {"id": "b", "op": "read_csv", "path": "b.csv", "schema": {"id": "int"}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.csv": "id\n1\nx\n1,2\n", "b.csv": "id\ny\n"}, max_reject_ratio=1.0)
    assert res.quality == {"a": {"BAD_VALUE": 1, "BAD_ROW": 1}, "f": {}, "b": {"BAD_VALUE": 1}, "w": {}}
    assert res.quality_total == {"BAD_VALUE": 2, "BAD_ROW": 1}
    assert sum(res.quality_total.values()) == len(res.rejects)


def test_quality_is_attached_to_threshold_error():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}}]
    with pytest.raises(sensorium.PipelineError) as exc:
        run(steps, {"a.csv": "id\nx\n1\n"})
    assert exc.value.result.quality == {"r": {"BAD_VALUE": 1}}
    assert exc.value.result.quality_total == {"BAD_VALUE": 1}


def test_empty_run_has_empty_quality():
    res = run([], {})
    assert res.quality == {} and res.quality_total == {}
