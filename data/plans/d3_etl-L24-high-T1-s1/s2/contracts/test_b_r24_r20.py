"""Boundary tests R24 (engine core) -> R20 (partitioned output)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def run(partition_by, text, path="out/d.csv"):
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"k": "int", "ts": "timestamp", "v": "str"}},
             {"id": "w", "op": "write_csv", "path": path, "partition_by": partition_by}]
    return ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": text})


def test_numeric_order_null_last_and_no_dir():
    res = run("k", "k,ts,v\n10,,a\n,,b\n9,,c\n10,,d\n", path="d.csv")
    assert list(res.outputs) == ["k=9/part.csv", "k=10/part.csv", "k=__null__/part.csv"]
    assert res.outputs["k=10/part.csv"] == "ts,v\n,a\n,d\n"
    assert res.outputs["k=__null__/part.csv"] == "ts,v\n,b\n"


def test_local_timestamp_partitions_by_utc_date():
    res = run("ts", "k,ts,v\n1,2024-01-01T21:00:00,a\n2,2024-01-02T01:00:00Z,b\n")
    assert res.outputs == {"out/ts=2024-01-02/part.csv": "k,v\n1,a\n2,b\n"}


def test_unknown_partition_column():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"k": "int"}},
             {"id": "w", "op": "write_csv", "path": "o.csv", "partition_by": "zz"}]
    assert [i.code for i in ff.Pipeline({"steps": steps}, Clock()).validate()] == ["UNKNOWN_COLUMN"]
