"""Boundary tests s24_s26: write_csv options <-> partitioned output."""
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


def test_partitions_use_options_and_null_goes_last():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"region": "str", "v": "int", "s": "str"}},
             {"id": "w", "op": "write_csv", "path": "out/x.csv", "partition_by": "region", "delimiter": ";",
              "columns": ["region", "v", "s"]}]
    res = run(steps, {"a.csv": "region,v,s\nb,1,x\n,2,y\na,3,z\n"})
    assert list(res.outputs) == ["out/region=a/part.csv", "out/region=b/part.csv", "out/region=__null__/part.csv"]
    assert res.outputs["out/region=a/part.csv"] == "v;s\n3;z\n"
    assert res.outputs["out/region=b/part.csv"] == "v;s\n1;x\n"
    assert res.outputs["out/region=__null__/part.csv"] == "v;s\n2;y\n"
    assert report(res)[1] == ("w", 3, 3, 3, 0, 0)


def test_path_without_directory():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"region": "str", "v": "int"}},
             {"id": "w", "op": "write_csv", "path": "x.csv", "partition_by": "region"}]
    res = run(steps, {"a.csv": "region,v\na,1\n"})
    assert res.outputs == {"region=a/part.csv": "v\n1\n"}


def test_offsetless_timestamp_partition_uses_utc_date():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"ts": "timestamp", "v": "int"}},
             {"id": "w", "op": "write_csv", "path": "o/d.csv", "partition_by": "ts"}]
    res = run(steps, {"a.csv": "ts,v\n2024-01-01T22:00:00,1\n"})
    assert res.outputs == {"o/ts=2024-01-02/part.csv": "v\n1\n"}
