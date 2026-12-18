"""Boundary tests S02 (read_jsonl) -> S04 (glob)."""
import datetime
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}
R = {"id": "r", "op": "read_jsonl", "path": "logs/*.jsonl", "schema": {"id": "int"}}


def run(steps, inputs, state=None, **top):
    d = {"steps": steps, "max_reject_ratio": 1.0}
    d.update(top)
    return sensorium.Pipeline(d, Clock(), state).run(inputs)


def test_jsonl_glob_order_sources_and_lines():
    res = run([R, W], {"logs/2.jsonl": '\n{"id":"x"}\n{"id":3}\n', "logs/1.jsonl": '{"id":1}\n'})
    assert res.outputs["out.csv"] == "id\n1\n3\n"
    assert [(x.source, x.line, x.code) for x in res.rejects] == [("logs/2.jsonl", 2, "BAD_VALUE")]
    assert res.report[0].rows_in == 3


def test_jsonl_glob_no_match():
    with pytest.raises(sensorium.PipelineError) as e:
        run([R, W], {"logs/a.txt": "{}\n"})
    assert [i.code for i in e.value.issues] == ["MISSING_INPUT"]
