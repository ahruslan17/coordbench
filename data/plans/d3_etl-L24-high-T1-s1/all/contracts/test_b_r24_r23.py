"""Boundary tests R24 (engine core) -> R23 (explain)."""
import datetime as _dt

import pytest

import freightflow as ff


class Clock:
    def __init__(self):
        self.calls = 0

    def now(self):
        self.calls += 1
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def test_explain_uses_execution_order_and_refs():
    steps = [
        {"id": "w", "op": "write_csv", "path": "o.csv", "input": "s"},
        {"id": "s", "op": "select", "input": "r", "columns": ["id"], "rename": {"id": "k"}},
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "n": "str"}},
    ]
    clock = Clock()
    plan = ff.Pipeline({"steps": steps}, clock).explain()
    assert [p.step for p in plan] == ["r", "s", "w"]
    assert [list(p.inputs) for p in plan] == [[], ["r"], ["s"]]
    assert list(plan[0].columns) == [("id", "int"), ("n", "str")]
    assert list(plan[1].columns) == [("k", "int")]
    assert clock.calls == 0


def test_explain_raises_validation_issues():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}},
             {"id": "s", "op": "select", "columns": ["nope"]}]
    p = ff.Pipeline({"steps": steps}, Clock())
    issues = p.validate()
    assert [i.code for i in issues] == ["UNKNOWN_COLUMN"]
    with pytest.raises(ff.PipelineError) as exc:
        p.explain()
    assert [i.code for i in exc.value.issues] == ["UNKNOWN_COLUMN"]


def test_explain_empty_steps():
    assert list(ff.Pipeline({"steps": []}, Clock()).explain()) == []
