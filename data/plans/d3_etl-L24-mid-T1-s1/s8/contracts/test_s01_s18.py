"""Boundary tests s01_s18: writers -> partitioned output."""
import sys
from datetime import datetime, timezone
from pathlib import Path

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


def test_null_partition_last_no_dir_and_passthrough():
    steps = [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"region": "str", "v": "int"}},
        {"id": "w", "op": "write_csv", "path": "data.csv", "partition_by": "region"},
        {"id": "w2", "op": "write_csv", "path": "all.csv"},
    ]
    res = run(steps, {"a.csv": "region,v\nb,1\n,2\na,3\n"})
    assert list(res.outputs) == ["region=a/part.csv", "region=b/part.csv", "region=__null__/part.csv", "all.csv"]
    assert res.outputs["region=a/part.csv"] == "v\n3\n"
    assert res.outputs["region=__null__/part.csv"] == "v\n2\n"
    assert res.outputs["all.csv"] == "region,v\nb,1\n,2\na,3\n"
    assert rep(res)[1] == ("w", 3, 3, 3, 0, 0)


def test_int_partitions_in_typed_order():
    steps = [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"n": "int", "v": "int"}},
        {"id": "w", "op": "write_csv", "path": "p/x.csv", "partition_by": "n"},
    ]
    res = run(steps, {"a.csv": "n,v\n10,1\n9,2\n"})
    assert list(res.outputs) == ["p/n=9/part.csv", "p/n=10/part.csv"]


def test_unknown_partition_column():
    steps = [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"n": "int"}},
        {"id": "w", "op": "write_csv", "path": "p/x.csv", "partition_by": "zz"},
    ]
    issues = sensorium.Pipeline({"steps": steps}, Clock()).validate()
    assert [(i.code, i.step) for i in issues] == [("UNKNOWN_COLUMN", "w")]
