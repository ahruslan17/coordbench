"""Boundary tests S01 -> S13 (quality report)."""
import datetime

import freightflow
from freightflow.model import Reject, StepReport
from freightflow.quality import build_quality

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def test_build_quality_unit():
    report = [StepReport("b", 3, 1, 1, 0, 2), StepReport("a", 1, 1, 1, 0, 0), StepReport("c", 2, 1, 1, 0, 1)]
    rejects = [Reject("b", "x", 2, "BAD_ROW", "d"), Reject("b", "x", 3, "BAD_VALUE", "id"),
               Reject("c", "y", 2, "BAD_VALUE", "id")]
    quality, total = build_quality(report, rejects)
    assert list(quality) == ["b", "a", "c"]
    assert quality == {"b": {"BAD_ROW": 1, "BAD_VALUE": 1}, "a": {}, "c": {"BAD_VALUE": 1}}
    assert list(total.items()) == [("BAD_ROW", 1), ("BAD_VALUE", 2)]


def test_run_quality_invariants():
    d = {"steps": [{"id": "r1", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}},
                   {"id": "r2", "op": "read_jsonl", "path": "b.jsonl", "schema": {"id": "int"}},
                   {"id": "w", "op": "write_csv", "path": "out.csv"}],
         "max_reject_ratio": 1.0}
    res = freightflow.Pipeline(d, Clock()).run({"a.csv": "id\n1\n1,2\n", "b.jsonl": "{bad\n{\"id\":\"s\"}\n"})
    assert res.quality == {"r1": {"BAD_ROW": 1}, "r2": {"BAD_ROW": 1, "BAD_VALUE": 1}, "w": {}}
    assert res.quality_total == {"BAD_ROW": 2, "BAD_VALUE": 1}
    assert sum(res.quality_total.values()) == len(res.rejects)
    for r in res.report:
        assert sum(res.quality[r.step].values()) == r.rejected
