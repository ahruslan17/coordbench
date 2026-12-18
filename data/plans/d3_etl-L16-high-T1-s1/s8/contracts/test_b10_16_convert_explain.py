"""Boundary tests S10 -> S16 (explain of a convert step)."""
import datetime
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


STEPS = [
    {"id": "l", "op": "read_csv", "path": "a.csv", "schema": {"amount": "decimal", "currency": "str", "at": "timestamp"}},
    {"id": "rates", "op": "read_csv", "path": "rates.csv",
     "schema": {"currency": "str", "valid_from": "timestamp", "rate": "decimal"}},
    {"id": "c", "op": "convert", "input": "l", "amount": "amount", "currency": "currency", "at": "at",
     "rates": "rates", "target": "CZK"},
]


def test_convert_inputs_and_columns():
    plan = freightflow.Pipeline({"steps": STEPS}, Clock()).explain()
    assert list(plan[2].inputs) == ["l", "rates"]
    assert [tuple(c) for c in plan[2].columns] == [
        ("amount", "decimal"), ("currency", "str"), ("at", "timestamp"), ("amount_czk", "decimal")]


def test_convert_issue_raises():
    bad = STEPS[:2] + [dict(STEPS[2], target="EUR")]
    with pytest.raises(freightflow.PipelineError) as e:
        freightflow.Pipeline({"steps": bad}, Clock()).explain()
    assert [i.code for i in e.value.issues] == ["BAD_STEP"]
