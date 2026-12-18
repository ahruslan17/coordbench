"""Boundary tests S02 -> S03 (read_fixed with glob paths)."""
import datetime

import pytest

import freightflow

UTC = datetime.timezone.utc
FIELDS = [{"name": "id", "start": 0, "width": 2, "type": "int"}]


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def run(steps, inputs):
    return freightflow.Pipeline({"steps": steps, "max_reject_ratio": 1.0}, Clock()).run(inputs)


def test_fixed_glob_order_and_sources():
    steps = [{"id": "r", "op": "read_fixed", "path": "f/*.txt", "fields": FIELDS},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"f/b.txt": " 3\n4\n", "f/a.txt": " 1\n 2\n"})
    assert res.outputs["out.csv"] == "id\n1\n2\n3\n"
    assert [(x.source, x.line, x.code) for x in res.rejects] == [("f/b.txt", 2, "BAD_ROW")]
    assert res.report[0].rows_in == 4


def test_fixed_glob_missing_input():
    steps = [{"id": "fx", "op": "read_fixed", "path": "f/*.txt", "fields": FIELDS}]
    with pytest.raises(freightflow.PipelineError) as exc:
        run(steps, {"g/a.txt": " 1\n"})
    assert [(i.code, i.step) for i in exc.value.issues] == [("MISSING_INPUT", "fx")]
