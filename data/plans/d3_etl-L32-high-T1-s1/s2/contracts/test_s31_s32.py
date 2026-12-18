"""Boundary tests s31_s32: explain <-> topological order."""
import datetime

import pytest

import sensorium

UTC = datetime.timezone.utc


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)

    def now(self):
        return self._now


def test_explain_follows_dependency_order_and_matches_run():
    steps = [{"id": "w", "op": "write_csv", "path": "out.csv", "input": "s"},
             {"id": "s", "op": "select", "input": "r", "columns": ["id"]},
             {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}}]
    p = sensorium.Pipeline({"steps": steps}, Clock())
    plan = p.explain()
    assert [(s.step, list(s.inputs)) for s in plan] == [("r", []), ("s", ["r"]), ("w", ["s"])]
    assert [r.step for r in p.run({"a.csv": "id\n1\n"}).report] == [s.step for s in plan]


def test_explain_raises_on_cycle():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}},
             {"id": "s", "op": "select", "input": "w", "columns": ["id"]},
             {"id": "w", "op": "write_csv", "path": "out.csv", "input": "s"}]
    with pytest.raises(sensorium.PipelineError) as exc:
        sensorium.Pipeline({"steps": steps}, Clock()).explain()
    assert [(i.code, i.step) for i in exc.value.issues] == [("CYCLE", None)]
