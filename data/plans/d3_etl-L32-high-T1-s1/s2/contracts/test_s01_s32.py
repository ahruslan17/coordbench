"""Boundary tests s01_s32: engine ordering <-> topological order and cycles."""
import datetime

import pytest

import sensorium

UTC = datetime.timezone.utc


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)

    def now(self):
        return self._now


def issues(steps):
    return [(i.code, i.step, i.message) for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def test_ready_steps_run_in_list_order():
    steps = [{"id": "w", "op": "write_csv", "path": "out.csv", "input": "j"},
             {"id": "j", "op": "join", "input": "l", "right": "rr", "on": [["id", "rid"]], "how": "inner"},
             {"id": "rr", "op": "read_csv", "path": "r.csv", "schema": {"rid": "int", "v": "str"}},
             {"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int"}}]
    res = sensorium.Pipeline({"steps": steps}, Clock()).run({"l.csv": "id\n1\n", "r.csv": "rid,v\n1,x\n"})
    assert [r.step for r in res.report] == ["rr", "l", "j", "w"]
    assert res.outputs["out.csv"] == "id,v\n1,x\n"


def test_cycle_message_lists_only_cycle_members_in_list_order():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}},
             {"id": "a", "op": "select", "input": "b", "columns": ["id"]},
             {"id": "b", "op": "select", "input": "a", "columns": ["id"]},
             {"id": "z", "op": "select", "input": "b", "columns": ["id"]}]
    assert issues(steps) == [("CYCLE", None, "a, b")]
    with pytest.raises(sensorium.PipelineError) as exc:
        sensorium.Pipeline({"steps": steps}, Clock()).run({"a.csv": "id\n1\n"})
    assert [i.code for i in exc.value.issues] == ["CYCLE"]


def test_self_reference_is_a_cycle():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}},
             {"id": "s", "op": "select", "input": "s", "columns": ["id"]}]
    assert issues(steps) == [("CYCLE", None, "s")]


def test_unknown_reference_still_reported():
    steps = [{"id": "s", "op": "select", "input": "nope", "columns": ["id"]}]
    assert [i[0] for i in issues(steps)] == ["UNKNOWN_STEP"]
