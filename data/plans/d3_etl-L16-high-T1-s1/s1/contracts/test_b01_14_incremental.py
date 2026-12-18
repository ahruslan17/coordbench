"""Boundary tests S01 -> S14 (incremental readers and state commit)."""
import copy
import datetime
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


STEPS = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"ts": "timestamp", "v": "int"},
          "incremental": {"column": "ts"}},
         {"id": "w", "op": "write_csv", "path": "out.csv"}]
TEXT = "ts,v\n2024-01-01T00:00:00Z,1\n2024-01-01T02:00:00Z,2\n2024-01-01T03:00:00Z,3\n"


def rep(res):
    return [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report]


def test_second_run_filters_everything():
    state = {}
    first = freightflow.Pipeline({"steps": STEPS}, Clock(), state).run({"a.csv": TEXT})
    assert first.outputs["out.csv"] == "ts,v\n" + TEXT.split("\n", 1)[1]
    assert state != {}
    second = freightflow.Pipeline({"steps": STEPS}, Clock(), state).run({"a.csv": TEXT})
    assert second.outputs["out.csv"] == "ts,v\n"
    assert rep(second) == [("r", 3, 0, 0, 3, 0), ("w", 0, 0, 0, 0, 0)]


def test_new_rows_after_watermark():
    state = {}
    freightflow.Pipeline({"steps": STEPS}, Clock(), state).run({"a.csv": TEXT})
    res = freightflow.Pipeline({"steps": STEPS}, Clock(), state).run(
        {"a.csv": TEXT + ",9\n2024-01-01T04:00:00Z,4\n"})
    assert res.outputs["out.csv"] == "ts,v\n2024-01-01T04:00:00Z,4\n"
    assert rep(res)[0] == ("r", 5, 1, 1, 4, 0)


def test_state_unchanged_when_run_raises():
    state = {}
    freightflow.Pipeline({"steps": STEPS}, Clock(), state).run({"a.csv": TEXT})
    before = copy.deepcopy(state)
    with pytest.raises(freightflow.PipelineError):
        freightflow.Pipeline({"steps": STEPS + [{"id": "r2", "op": "read_csv", "path": "missing.csv",
                                                 "schema": {"x": "int"}}]}, Clock(), state).run(
            {"a.csv": TEXT + "2024-01-02T00:00:00Z,5\n"})
    assert state == before


def test_state_none_behaves_as_first_run():
    res = freightflow.Pipeline({"steps": STEPS}, Clock()).run({"a.csv": TEXT})
    assert rep(res)[0] == ("r", 3, 3, 3, 0, 0)
