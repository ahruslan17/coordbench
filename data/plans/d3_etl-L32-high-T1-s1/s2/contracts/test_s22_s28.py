"""Boundary tests s22_s28: reject threshold <-> incremental state commit."""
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


STEPS = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"ts": "timestamp", "v": "int"},
          "incremental": {"column": "ts"}},
         {"id": "w", "op": "write_csv", "path": "out.csv"}]


def test_too_many_rejects_leaves_state_untouched():
    state = {}
    with pytest.raises(sensorium.PipelineError) as exc:
        run(STEPS, {"a.csv": "ts,v\n2024-01-01T00:00:00Z,1\nx,2\n"}, state=state)
    assert [i.code for i in exc.value.issues] == ["TOO_MANY_REJECTS"]
    assert state == {}


def test_failed_run_does_not_advance_watermark():
    state = {}
    run(STEPS, {"a.csv": "ts,v\n2024-01-01T00:00:00Z,1\n"}, state=state)
    snapshot = dict(state)
    with pytest.raises(sensorium.PipelineError):
        run(STEPS, {"a.csv": "ts,v\n2024-02-01T00:00:00Z,1\nx,2\n"}, state=state)
    assert state == snapshot
    res = run(STEPS, {"a.csv": "ts,v\n2024-01-15T00:00:00Z,5\n"}, state=state)
    assert res.outputs["out.csv"] == "ts,v\n2024-01-15T00:00:00Z,5\n"


def test_missing_input_leaves_state_untouched():
    state = {"keep": "me"}
    with pytest.raises(sensorium.PipelineError):
        run(STEPS, {}, state=state)
    assert state == {"keep": "me"}
