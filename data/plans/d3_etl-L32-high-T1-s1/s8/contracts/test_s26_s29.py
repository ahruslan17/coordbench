"""Boundary tests s26_s29: partitioned writers <-> merge mode."""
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


def report(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def test_merge_per_partition_file():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"region": "str", "id": "int", "v": "str"}},
             {"id": "w", "op": "write_csv", "path": "out/data.csv", "partition_by": "region", "mode": "merge",
              "key": ["id"]}]
    res = run(steps, {"a.csv": "region,id,v\na,2,Y\nb,3,z\n", "out/region=a/part.csv": "id,v\n1,x\n2,y\n"})
    assert res.outputs == {"out/region=a/part.csv": "id,v\n1,x\n2,Y\n", "out/region=b/part.csv": "id,v\n3,z\n"}
    assert report(res)[1] == ("w", 2, 2, 2, 0, 0)


def test_jsonl_merge_is_idempotent():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "v": "str"}},
             {"id": "w", "op": "write_jsonl", "path": "out.jsonl", "mode": "merge", "key": ["id"]}]
    inputs = {"a.csv": "id,v\n1,b\n2,c\n", "out.jsonl": '{"id":1,"v":"a"}\n'}
    first = run(steps, inputs)
    assert first.outputs["out.jsonl"] == '{"id":1,"v":"b"}\n{"id":2,"v":"c"}\n'
    second = run(steps, {**inputs, "out.jsonl": first.outputs["out.jsonl"]})
    assert second.outputs == first.outputs


def test_repeated_key_in_stream_replaces_in_place():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "name": "str"}},
             {"id": "w", "op": "write_csv", "path": "out.csv", "mode": "merge", "key": ["id"]}]
    res = run(steps, {"a.csv": "id,name\n5,a\n5,b\n"})
    assert res.outputs["out.csv"] == "id,name\n5,b\n"
    assert report(res)[1] == ("w", 2, 2, 2, 0, 0)


def test_overwrite_default_ignores_existing_output():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.csv": "id\n2\n", "out.csv": "id\n1\n"})
    assert res.outputs["out.csv"] == "id\n2\n"


def test_merge_validation():
    def codes(**params):
        steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}},
                 {"id": "w", "op": "write_csv", "path": "out.csv", **params}]
        return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]
    assert codes(mode="merge") == ["BAD_STEP"]
    assert codes(mode="append", key=["id"]) == ["BAD_STEP"]
    assert codes(mode="merge", key=["zz"]) == ["UNKNOWN_COLUMN"]
