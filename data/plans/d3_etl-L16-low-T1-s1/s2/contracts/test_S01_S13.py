"""Boundary tests S01 (engine run loop) -> S13 (reject threshold)."""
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
R = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"v": "int"}}


def pipe(steps, **top):
    d = {"steps": steps}
    d.update(top)
    return sensorium.Pipeline(d, Clock())


def test_default_ratio_raises_with_full_result():
    good = "v\n" + "".join("%d\n" % i for i in range(1, 11))
    assert pipe([R, W]).run({"a.csv": good}).outputs["out.csv"].count("\n") == 11
    bad = "v\nx\n" + "".join("%d\n" % i for i in range(1, 10))
    with pytest.raises(sensorium.PipelineError) as e:
        pipe([R, W]).run({"a.csv": bad})
    assert [(i.code, i.step) for i in e.value.issues] == [("TOO_MANY_REJECTS", None)]
    assert e.value.result.outputs["out.csv"].count("\n") == 10
    assert [(x.line, x.code) for x in e.value.result.rejects] == [(2, "BAD_VALUE")]
    assert e.value.result.report[0].rows_in == 10


def test_custom_ratio_and_filtered_rows_do_not_count():
    text = "v\n1\nx\n3\n-1\n"
    f = {"id": "f", "op": "filter", "where": {"col": "v", "op": ">", "value": 0}}
    res = pipe([R, f, W], max_reject_ratio=0.25).run({"a.csv": text})
    assert res.outputs["out.csv"] == "v\n1\n3\n"
    with pytest.raises(sensorium.PipelineError):
        pipe([R, f, W], max_reject_ratio=0.2).run({"a.csv": text})


def test_empty_steps_and_bad_ratio():
    assert pipe([]).run({}).outputs == {}
    issues = pipe([R], max_reject_ratio="lots").validate()
    assert [(i.code, i.step) for i in issues] == [("BAD_STEP", None)]
