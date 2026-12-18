"""Boundary tests s01_s02: core engine -> read_jsonl."""
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    def now(self):
        return self._now


def run(steps, inputs, clock=None, state=None):
    return sensorium.Pipeline({"steps": steps}, clock or Clock(), state).run(inputs)


def rep(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def rej(res):
    return [(r.step, r.source, r.line, r.code) for r in res.rejects]


SCHEMA = {"a.b": "int", "d": "decimal", "s": "str"}


def test_public_api_exports():
    for name in ("Pipeline", "PipelineError", "Issue", "Reject", "StepReport", "PlanStep", "RunResult"):
        assert hasattr(sensorium, name)
    res = run([], {})
    assert res.outputs == {} and res.rejects == [] and res.report == [] and list(res.warnings) == []


def test_jsonl_types_rejects_and_report():
    text = (
        '{"a":{"b":1},"d":1.50,"s":"x"}\n'
        '{"a":{"b":"2"},"d":2,"s":"y"}\n'
        'not json\n'
        '\n'
        '{"a":{"b":3},"d":"4.25","s":null}\n'
    )
    steps = [
        {"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": SCHEMA},
        {"id": "w", "op": "write_csv", "path": "out.csv"},
    ]
    res = run(steps, {"a.jsonl": text})
    assert res.outputs["out.csv"] == "a.b,d,s\n1,1.50,x\n3,4.25,\n"
    assert rej(res) == [("r", "a.jsonl", 2, "BAD_VALUE"), ("r", "a.jsonl", 3, "BAD_ROW")]
    assert "a.b" in res.rejects[0].detail
    assert rep(res) == [("r", 4, 2, 2, 0, 2), ("w", 2, 2, 2, 0, 0)]


def test_jsonl_bool_is_not_int_and_bytes_input():
    steps = [
        {"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"i": "int"}},
        {"id": "w", "op": "write_csv", "path": "out.csv"},
    ]
    res = run(steps, {"a.jsonl": b'{"i":true}\n{"i":7}\n'})
    assert res.outputs["out.csv"] == "i\n7\n"
    assert rej(res) == [("r", "a.jsonl", 1, "BAD_VALUE")]


def test_jsonl_missing_input_raises():
    steps = [{"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"i": "int"}}]
    with pytest.raises(sensorium.PipelineError) as exc:
        run(steps, {})
    assert [(i.code, i.step) for i in exc.value.issues] == [("MISSING_INPUT", "r")]


def test_jsonl_bad_schema_is_bad_step():
    steps = [{"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"i": "float"}}]
    issues = sensorium.Pipeline({"steps": steps}, Clock()).validate()
    assert [(i.code, i.step) for i in issues] == [("BAD_STEP", "r")]
