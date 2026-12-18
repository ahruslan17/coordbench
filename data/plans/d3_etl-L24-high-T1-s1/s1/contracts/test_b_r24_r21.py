"""Boundary tests R24 (engine core) -> R21 (incremental runs)."""
import datetime as _dt

import pytest

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def steps(extra_top=None):
    d = {"steps": [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"ts": "timestamp", "v": "int"},
                    "incremental": {"column": "ts"}},
                   {"id": "w", "op": "write_csv", "path": "o.csv"}]}
    if extra_top:
        d.update(extra_top)
    return d


def test_watermark_in_utc_and_second_run_emits_only_newer_rows():
    state = {}
    ff.Pipeline(steps(), Clock(), state).run({"a.csv": "ts,v\n2024-01-01T01:00:00+01:00,1\n"})
    res = ff.Pipeline(steps(), Clock(), state).run(
        {"a.csv": "ts,v\n2024-01-01T00:00:00Z,1\n2024-01-01T00:00:01Z,2\n"})
    assert res.outputs["o.csv"] == "ts,v\n2024-01-01T00:00:01Z,2\n"
    r = res.report[0]
    assert (r.rows_in, r.rows_out, r.filtered) == (2, 1, 1)


def test_state_unchanged_when_run_raises():
    state = {}
    d = {"steps": steps()["steps"] + [{"id": "r2", "op": "read_csv", "path": "missing.csv", "schema": {"x": "int"}}]}
    with pytest.raises(ff.PipelineError):
        ff.Pipeline(d, Clock(), state).run({"a.csv": "ts,v\n2024-01-01T00:00:00Z,1\n"})
    assert state == {}


def test_too_many_rejects_leaves_state_unchanged():
    state = {}
    with pytest.raises(ff.PipelineError) as exc:
        ff.Pipeline(steps({"max_rejects": 0}), Clock(), state).run(
            {"a.csv": "ts,v\n2024-01-01T00:00:00Z,1\nbad,2\n"})
    assert [i.code for i in exc.value.issues] == ["TOO_MANY_REJECTS"]
    assert state == {}


def test_state_none_is_allowed():
    res = ff.Pipeline(steps(), Clock(), None).run({"a.csv": "ts,v\n2024-01-01T00:00:00Z,1\n"})
    assert res.outputs["o.csv"] == "ts,v\n2024-01-01T00:00:00Z,1\n"
