"""Boundary tests s11_s31: join schema/refs <-> explain."""
import datetime

import pytest

import sensorium

UTC = datetime.timezone.utc


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)

    def now(self):
        return self._now


def steps(right="rr"):
    return [{"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int", "name": "str"}},
            {"id": "rr", "op": "read_csv", "path": "r.csv", "schema": {"rid": "int", "name": "str"}},
            {"id": "j", "op": "join", "input": "l", "right": right, "on": [["id", "rid"]], "how": "left"},
            {"id": "w", "op": "write_csv", "path": "out.csv"}]


def test_explain_join_columns_and_inputs():
    plan = sensorium.Pipeline({"steps": steps()}, Clock()).explain()
    assert [(p.step, p.op, list(p.inputs)) for p in plan] == [
        ("l", "read_csv", []), ("rr", "read_csv", []), ("j", "join", ["l", "rr"]), ("w", "write_csv", ["j"])]
    joined = [("id", "int"), ("name", "str"), ("name_r", "str")]
    assert [tuple(c) for c in plan[2].columns] == joined
    assert [tuple(c) for c in plan[3].columns] == joined


def test_explain_raises_on_unknown_right():
    with pytest.raises(sensorium.PipelineError) as exc:
        sensorium.Pipeline({"steps": steps(right="nope")}, Clock()).explain()
    assert [i.code for i in exc.value.issues] == ["UNKNOWN_STEP"]
