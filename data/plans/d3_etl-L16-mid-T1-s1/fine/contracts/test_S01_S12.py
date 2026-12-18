"""Boundary tests S01 -> S12 (max_reject_ratio)."""
import datetime

import pytest

import freightflow

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def two_readers(ratio=None):
    d = {"steps": [{"id": "a", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}},
                   {"id": "b", "op": "read_jsonl", "path": "b.jsonl", "schema": {"id": "int"}}]}
    if ratio is not None:
        d["max_reject_ratio"] = ratio
    return freightflow.Pipeline(d, Clock())


INPUTS = {"a.csv": "id\n1\nx\n3\n4\n5\n", "b.jsonl": '{"id":1}\n{"id":"y"}\n{"id":3}\n{"id":4}\n{"id":5}\n'}


def test_threshold_counts_all_readers_and_equality_passes():
    res = two_readers(0.2).run(INPUTS)  # 2 rejects / 10 lines = 0.2
    assert len(res.rejects) == 2


def test_exceeding_raises_with_complete_result():
    with pytest.raises(freightflow.PipelineError) as exc:
        two_readers(0.19).run(INPUTS)
    assert [(i.code, i.step) for i in exc.value.issues] == [("TOO_MANY_REJECTS", None)]
    result = exc.value.result
    assert [r.step for r in result.report] == ["a", "b"]
    assert result.quality_total == {"BAD_VALUE": 2}


def test_default_ratio():
    with pytest.raises(freightflow.PipelineError):
        two_readers().run(INPUTS)


def test_no_lines_no_raise_and_other_errors_have_no_result():
    res = two_readers(0.0).run({"a.csv": "id\n", "b.jsonl": ""})
    assert res.rejects == []
    with pytest.raises(freightflow.PipelineError) as exc:
        two_readers(0.0).run({})
    assert exc.value.result is None


def test_invalid_ratio():
    issues = two_readers(2).validate()
    assert [(i.code, i.step) for i in issues] == [("BAD_STEP", None)]
    issues = two_readers("x").validate()
    assert [(i.code, i.step) for i in issues] == [("BAD_STEP", None)]
