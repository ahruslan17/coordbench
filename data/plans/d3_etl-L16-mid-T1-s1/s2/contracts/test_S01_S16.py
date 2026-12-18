"""Boundary tests S01 -> S16 (forward references, topological order, CYCLE)."""
import datetime

import pytest

import freightflow

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def pipeline(steps):
    return freightflow.Pipeline({"steps": steps, "max_reject_ratio": 1.0}, Clock())


def test_ready_ties_broken_by_list_index():
    steps = [{"id": "w2", "op": "write_csv", "path": "b_out.csv", "input": "b"},
             {"id": "w1", "op": "write_csv", "path": "a_out.csv", "input": "a"},
             {"id": "b", "op": "read_csv", "path": "b.csv", "schema": {"id": "int"}},
             {"id": "a", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}}]
    res = pipeline(steps).run({"a.csv": "id\nx\n", "b.csv": "id\ny\n"})
    assert [r.step for r in res.report] == ["b", "w2", "a", "w1"]
    assert [x.step for x in res.rejects] == ["b", "a"]
    assert list(res.quality) == ["b", "w2", "a", "w1"]


def test_unknown_reference_still_reported():
    steps = [{"id": "s", "op": "select", "input": "ghost", "columns": ["id"]}]
    assert [(i.code, i.step) for i in pipeline(steps).validate()] == [("UNKNOWN_STEP", "s")]


def test_self_cycle_and_downstream_silence():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}},
             {"id": "x", "op": "select", "input": "x", "columns": ["id"]},
             {"id": "y", "op": "select", "input": "x", "columns": ["nope"]}]
    issues = pipeline(steps).validate()
    assert [(i.code, i.step) for i in issues] == [("CYCLE", None)]
    assert issues[0].message == "x"


def test_two_cycles_ordered_and_run_raises():
    steps = [{"id": "c", "op": "select", "input": "d", "columns": ["id"]},
             {"id": "a", "op": "select", "input": "b", "columns": ["id"]},
             {"id": "b", "op": "select", "input": "a", "columns": ["id"]},
             {"id": "d", "op": "select", "input": "c", "columns": ["id"]}]
    issues = pipeline(steps).validate()
    assert [i.code for i in issues] == ["CYCLE", "CYCLE"]
    assert [i.message for i in issues] == ["c, d", "a, b"]
    with pytest.raises(freightflow.PipelineError) as exc:
        pipeline(steps).run({})
    assert [i.code for i in exc.value.issues] == ["CYCLE", "CYCLE"]
