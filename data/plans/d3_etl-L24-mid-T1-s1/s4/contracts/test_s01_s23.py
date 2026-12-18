"""Boundary tests s01_s23: core engine -> explain()."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class ExplodingClock:
    def now(self):
        raise AssertionError("explain() must not read the clock")


class NoTouchState(dict):
    def __getitem__(self, key):
        raise AssertionError("explain() must not read state")

    def get(self, key, default=None):
        raise AssertionError("explain() must not read state")

    def __setitem__(self, key, value):
        raise AssertionError("explain() must not write state")


STEPS = [
    {"id": "r", "op": "read_csv", "path": "a.csv",
     "schema": {"id": "int", "name": "str", "t": "timestamp", "x": "decimal"}},
    {"id": "s", "op": "select", "columns": ["t", "id", "x"], "rename": {"t": "ts"}},
    {"id": "f", "op": "filter", "where": {"col": "id", "op": ">", "value": 1}},
    {"id": "w", "op": "write_csv", "path": "out.csv"},
]


def test_columns_and_inputs_without_inputs_clock_or_state():
    plan = sensorium.Pipeline({"steps": STEPS}, ExplodingClock(), NoTouchState()).explain()
    assert [(p.step, p.op, list(p.inputs)) for p in plan] == [
        ("r", "read_csv", []), ("s", "select", ["r"]), ("f", "filter", ["s"]), ("w", "write_csv", ["f"])]
    assert [list(p.columns) for p in plan] == [
        [("id", "int"), ("name", "str"), ("t", "timestamp"), ("x", "decimal")],
        [("ts", "timestamp"), ("id", "int"), ("x", "decimal")],
        [("ts", "timestamp"), ("id", "int"), ("x", "decimal")],
        [("ts", "timestamp"), ("id", "int"), ("x", "decimal")],
    ]


def test_explain_raises_like_run():
    bad = [STEPS[0], {"id": "s", "op": "select", "columns": ["zz"]}]
    with pytest.raises(sensorium.PipelineError) as exc:
        sensorium.Pipeline({"steps": bad}, ExplodingClock()).explain()
    assert [(i.code, i.step) for i in exc.value.issues] == [("UNKNOWN_COLUMN", "s")]


def test_empty_definition():
    assert list(sensorium.Pipeline({"steps": []}, ExplodingClock()).explain()) == []
