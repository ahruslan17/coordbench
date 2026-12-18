"""Boundary tests s01_s22: engine result <-> reject threshold."""
import datetime

import pytest

import sensorium

UTC = datetime.timezone.utc


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)

    def now(self):
        return self._now


def run(steps, inputs, clock=None, state=None, **top):
    return sensorium.Pipeline({"steps": steps, **top}, clock or Clock(), state).run(inputs)


TWO_READERS = [{"id": "a", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}},
               {"id": "b", "op": "read_csv", "path": "b.csv", "schema": {"id": "int"}},
               {"id": "w", "op": "write_csv", "path": "out.csv", "input": "b"}]


def test_denominator_is_all_reader_lines():
    good = "id\n1\n2\n3\n4\n5\n"
    res = run(TWO_READERS, {"a.csv": good, "b.csv": "id\nx\ny\n3\n4\n5\n"})
    assert len(res.rejects) == 2
    with pytest.raises(sensorium.PipelineError) as exc:
        run(TWO_READERS, {"a.csv": good, "b.csv": "id\nx\ny\nz\n4\n5\n"})
    assert [(i.code, i.step) for i in exc.value.issues] == [("TOO_MANY_REJECTS", None)]
    assert exc.value.result.outputs["out.csv"] == "id\n4\n5\n"
    assert len(exc.value.result.rejects) == 3


def test_custom_ratio_and_no_lines():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}}]
    with pytest.raises(sensorium.PipelineError):
        run(steps, {"a.csv": "id\nx\n1\n2\n3\n4\n"}, max_reject_ratio=0.1)
    assert run(steps, {"a.csv": "id\n"}, max_reject_ratio=0).rejects == []


def test_invalid_ratio_is_bad_step():
    definition = {"steps": [], "max_reject_ratio": "lots"}
    issues = sensorium.Pipeline(definition, Clock()).validate()
    assert [(i.code, i.step) for i in issues] == [("BAD_STEP", None)]
