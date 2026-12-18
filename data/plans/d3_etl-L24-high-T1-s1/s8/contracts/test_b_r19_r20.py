"""Boundary tests R19 (write_jsonl) -> R20 (partitioned output)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def test_jsonl_partitions_with_nest_and_null_last():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"g": "str", "a.b": "int"}},
             {"id": "w", "op": "write_jsonl", "path": "out/x.jsonl", "partition_by": "g", "nest": True}]
    res = ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": "g,a.b\nz,1\n,2\nm,3\n"})
    assert list(res.outputs) == ["out/g=m/part.jsonl", "out/g=z/part.jsonl", "out/g=__null__/part.jsonl"]
    assert res.outputs["out/g=m/part.jsonl"] == '{"a":{"b":3}}\n'
    assert res.outputs["out/g=__null__/part.jsonl"] == '{"a":{"b":2}}\n'
