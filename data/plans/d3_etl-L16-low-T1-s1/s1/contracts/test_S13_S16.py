"""Boundary tests S13 (threshold, run ordering) -> S16 (incremental state safety)."""
import datetime
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}
R = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"ts": "timestamp", "v": "int"}, "incremental": {"column": "ts"}}
GOOD = "ts,v\n2024-01-01T01:00:00Z,1\n2024-01-01T02:00:00Z,2\n"


def pipe(state, steps=None, **top):
    d = {"steps": steps or [R, W]}
    d.update(top)
    return sensorium.Pipeline(d, Clock(), state)


def test_too_many_rejects_leaves_state_unchanged():
    state = {}
    with pytest.raises(sensorium.PipelineError) as e:
        pipe(state).run({"a.csv": "ts,v\n2024-01-01T01:00:00Z,1\nbad,2\n"})
    assert [i.code for i in e.value.issues] == ["TOO_MANY_REJECTS"]
    assert state == {}


def test_failed_run_keeps_previous_watermark():
    state = {}
    pipe(state).run({"a.csv": GOOD})
    snapshot = dict(state)
    assert snapshot != {}
    with pytest.raises(sensorium.PipelineError):
        pipe(state).run({"a.csv": "ts,v\n2024-01-02T00:00:00Z,1\n2024-01-02T01:00:00Z,x\n"})
    assert state == snapshot
    with pytest.raises(sensorium.PipelineError):
        pipe(state).run({})
    assert state == snapshot
    res = pipe(state).run({"a.csv": "ts,v\n2024-01-02T00:00:00Z,1\n"})
    assert res.outputs["out.csv"] == "ts,v\n2024-01-02T00:00:00Z,1\n"


def test_watermark_drops_do_not_count_as_rejects():
    state = {}
    pipe(state).run({"a.csv": GOOD})
    res = pipe(state).run({"a.csv": GOOD})
    assert res.rejects == []
    assert [(x.step, x.rows_in, x.rows_out, x.filtered) for x in res.report][0] == ("r", 2, 0, 2)


def test_validation_error_leaves_state_unchanged():
    state = {"r": "2024-01-01T00:00:00Z"}
    bad = [dict(R, op="read_xml"), W]
    with pytest.raises(sensorium.PipelineError):
        pipe(state, bad).run({"a.csv": GOOD})
    assert state == {"r": "2024-01-01T00:00:00Z"}
