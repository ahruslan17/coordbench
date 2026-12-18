"""Boundary tests S12 -> S15 (state unchanged when run raises)."""
import datetime

import pytest

import freightflow

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def definition(ratio):
    return {"steps": [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"ts": "timestamp"},
                       "incremental": {"column": "ts"}}],
            "max_reject_ratio": ratio}


def test_too_many_rejects_keeps_state():
    state = {"freightflow.watermark.r": "2024-01-01T00:00:00Z", "other": "keep"}
    before = dict(state)
    with pytest.raises(freightflow.PipelineError) as exc:
        freightflow.Pipeline(definition(0.1), Clock(), state).run({"a.csv": "ts\n2024-02-01T00:00:00Z\nbad\n"})
    assert [i.code for i in exc.value.issues] == ["TOO_MANY_REJECTS"]
    assert dict(state) == before
    r = exc.value.result.report[0]
    assert (r.rows_in, r.rows_out, r.filtered, r.rejected) == (2, 1, 0, 1)


def test_missing_input_keeps_state():
    state = {}
    with pytest.raises(freightflow.PipelineError):
        freightflow.Pipeline(definition(1.0), Clock(), state).run({})
    assert state == {}


def test_success_commits():
    state = {}
    freightflow.Pipeline(definition(1.0), Clock(), state).run({"a.csv": "ts\n2024-02-01T00:00:00Z\nbad\n"})
    assert state == {"freightflow.watermark.r": "2024-02-01T00:00:00Z"}
