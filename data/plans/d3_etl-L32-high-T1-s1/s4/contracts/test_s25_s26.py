"""Boundary tests s25_s26: write_jsonl <-> partitioned output."""
import datetime

import sensorium

UTC = datetime.timezone.utc


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)

    def now(self):
        return self._now


def run(steps, inputs, clock=None, state=None, **top):
    return sensorium.Pipeline({"steps": steps, **top}, clock or Clock(), state).run(inputs)


def test_jsonl_partitions_in_typed_order():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"k": "int", "v": "str"}},
             {"id": "w", "op": "write_jsonl", "path": "p/data.jsonl", "partition_by": "k"}]
    res = run(steps, {"a.csv": "k,v\n10,a\n9,b\n,c\n"})
    assert list(res.outputs) == ["p/k=9/part.jsonl", "p/k=10/part.jsonl", "p/k=__null__/part.jsonl"]
    assert res.outputs["p/k=9/part.jsonl"] == '{"v":"b"}\n'
    assert res.outputs["p/k=__null__/part.jsonl"] == '{"v":"c"}\n'


def test_empty_stream_writes_no_partition_files():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"region": "str", "v": "int"}},
             {"id": "w", "op": "write_jsonl", "path": "p/data.jsonl", "partition_by": "region"}]
    res = run(steps, {"a.csv": "region,v\n"})
    assert res.outputs == {}
