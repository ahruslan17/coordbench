"""Boundary tests S05 (dict typespecs) -> S06 (allowed values)."""
import datetime
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402
from sensorium import values  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def run(steps, inputs, state=None, **top):
    d = {"steps": steps, "max_reject_ratio": 1.0}
    d.update(top)
    return sensorium.Pipeline(d, Clock(), state).run(inputs)


def codes(steps):
    return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def test_apply_allowed_api():
    ts = values.normalize_typespec({"type": "str", "allowed": ["Gold", "gold", "Silver"], "ignore_case": True})
    assert values.apply_allowed("GOLD", ts) == "Gold"
    assert values.apply_allowed(None, ts) is None
    with pytest.raises(values.NotAllowed):
        values.apply_allowed("bronze", ts)
    exact = values.normalize_typespec({"type": "str", "allowed": ["a"]})
    with pytest.raises(values.NotAllowed):
        values.apply_allowed("A", exact)


def test_first_failing_column_decides_and_null_passes():
    schema = {"n": "int", "s": {"type": "str", "allowed": ["a"]}}
    r = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema}
    res = run([r, W], {"a.csv": "n,s\nx,b\n1,b\n2,\n3,a\n"})
    assert res.outputs["out.csv"] == "n,s\n2,\n3,a\n"
    assert [(x.line, x.code) for x in res.rejects] == [(2, "BAD_VALUE"), (3, "NOT_ALLOWED")]
    assert "s" in res.rejects[1].detail


def test_allowed_in_jsonl_reader():
    r = {"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"s": {"type": "str", "allowed": ["x"]}}}
    res = run([r, W], {"a.jsonl": '{"s":"x"}\n{"s":"y"}\n'})
    assert res.outputs["out.csv"] == "s\nx\n"
    assert [(x.line, x.code) for x in res.rejects] == [(2, "NOT_ALLOWED")]


def test_bad_allowed_specs():
    r = {"id": "r", "op": "read_csv", "path": "a.csv"}
    assert codes([dict(r, schema={"n": {"type": "int", "allowed": ["1"]}})]) == ["BAD_STEP"]
    assert codes([dict(r, schema={"s": {"type": "str", "allowed": ["a"], "ignore_case": "yes"}})]) == ["BAD_STEP"]
    assert codes([dict(r, schema={"s": {"type": "str", "allowed": ["a"], "ignore_case": True}})]) == []
