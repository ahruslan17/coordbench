"""Boundary tests s23_s24: explain() -> dependency order."""
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime(2024, 1, 1, tzinfo=timezone.utc)


def test_explain_in_topological_order_with_forward_right_ref():
    steps = [
        {"id": "j", "op": "join", "input": "l", "right": "rr", "on": [["id", "rid"]], "how": "inner"},
        {"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int"}},
        {"id": "rr", "op": "read_csv", "path": "r.csv", "schema": {"rid": "int", "v": "str"}},
    ]
    plan = sensorium.Pipeline({"steps": steps}, Clock()).explain()
    assert [p.step for p in plan] == ["l", "rr", "j"]
    assert list(plan[2].inputs) == ["l", "rr"]
    assert list(plan[2].columns) == [("id", "int"), ("v", "str")]


def test_explain_raises_on_cycle():
    steps = [
        {"id": "a", "op": "select", "input": "b", "columns": ["id"]},
        {"id": "b", "op": "select", "input": "a", "columns": ["id"]},
    ]
    with pytest.raises(sensorium.PipelineError) as exc:
        sensorium.Pipeline({"steps": steps}, Clock()).explain()
    assert [(i.code, i.step) for i in exc.value.issues] == [("CYCLE", None)]
