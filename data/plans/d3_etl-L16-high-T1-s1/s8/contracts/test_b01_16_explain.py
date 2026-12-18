"""Boundary tests S01 -> S16 (explain over the engine's validation results)."""
import datetime
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    calls = 0

    def now(self):
        Clock.calls += 1
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


def test_plan_steps_and_columns():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "name": "str"}},
             {"id": "f", "op": "filter", "where": {"col": "id", "op": ">", "value": 1}},
             {"id": "s", "op": "select", "columns": ["name", "id"], "rename": {"name": "title"}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    state = {}
    plan = freightflow.Pipeline({"steps": steps}, Clock(), state).explain()
    assert [(p.step, p.op) for p in plan] == [("r", "read_csv"), ("f", "filter"), ("s", "select"), ("w", "write_csv")]
    assert [list(p.inputs) for p in plan] == [[], ["r"], ["f"], ["s"]]
    assert [list(map(tuple, p.columns)) for p in plan] == [
        [("id", "int"), ("name", "str")], [("id", "int"), ("name", "str")],
        [("title", "str"), ("id", "int")], [("title", "str"), ("id", "int")]]
    assert state == {}


def test_explicit_input_and_issues():
    steps = [{"id": "a", "op": "read_csv", "path": "a.csv", "schema": {"x": "int"}},
             {"id": "b", "op": "read_csv", "path": "b.csv", "schema": {"y": "str"}},
             {"id": "f", "op": "filter", "input": "a", "where": {"col": "x", "op": "==", "value": 1}}]
    plan = freightflow.Pipeline({"steps": steps}, Clock()).explain()
    assert list(plan[2].inputs) == ["a"]
    with pytest.raises(freightflow.PipelineError) as e:
        freightflow.Pipeline({"steps": steps + [{"id": "a", "op": "filter", "where": {"col": "x", "op": "==", "value": 1}}]},
                             Clock()).explain()
    assert "DUPLICATE_ID" in [i.code for i in e.value.issues]
