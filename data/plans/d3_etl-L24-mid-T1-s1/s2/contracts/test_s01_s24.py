"""Boundary tests s01_s24: core engine -> dependency order and cycles."""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime(2024, 1, 1, tzinfo=timezone.utc)


def test_topological_order_ties_by_list_position():
    steps = [
        {"id": "w", "op": "write_csv", "path": "out.csv", "input": "f"},
        {"id": "r2", "op": "read_csv", "path": "b.csv", "schema": {"id": "int"}},
        {"id": "f", "op": "filter", "input": "r1", "where": {"col": "id", "op": ">", "value": 1}},
        {"id": "r1", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}},
    ]
    res = sensorium.Pipeline({"steps": steps}, Clock()).run({"a.csv": "id\n1\n2\n", "b.csv": "id\n5\n"})
    assert [x.step for x in res.report] == ["r2", "r1", "f", "w"]
    assert res.outputs["out.csv"] == "id\n2\n"


def test_cycle_issue_without_cascades():
    steps = [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}},
        {"id": "alpha", "op": "select", "input": "gamma", "columns": ["id"]},
        {"id": "beta", "op": "select", "input": "alpha", "columns": ["id"]},
        {"id": "gamma", "op": "select", "input": "beta", "columns": ["id"]},
        {"id": "delta", "op": "select", "input": "gamma", "columns": ["nope"]},
    ]
    issues = sensorium.Pipeline({"steps": steps}, Clock()).validate()
    assert [(i.code, i.step) for i in issues] == [("CYCLE", None)]
    msg = issues[0].message
    assert msg.index("alpha") < msg.index("beta") < msg.index("gamma")
    assert "delta" not in msg


def test_self_reference_and_unknown_step():
    steps = [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}},
        {"id": "s", "op": "select", "input": "s", "columns": ["id"]},
    ]
    assert [(i.code, i.step) for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()] == [("CYCLE", None)]
    steps[1]["input"] = "missing"
    assert [(i.code, i.step) for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()] == [("UNKNOWN_STEP", "s")]
