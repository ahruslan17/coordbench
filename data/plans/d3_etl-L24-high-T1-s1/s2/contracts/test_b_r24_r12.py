"""Boundary tests R24 (engine core) -> R12 (bucket)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def run(size, text):
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"ts": "timestamp"}},
             {"id": "b", "op": "bucket", "ts": "ts", "size": size},
             {"id": "w", "op": "write_csv", "path": "o.csv"}]
    return ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": text})


def test_offsetless_input_is_new_york_then_bucketed_in_utc():
    res = run("1d", "ts\n2024-05-17T21:30:00\n")
    assert res.outputs["o.csv"] == "ts,bucket_start\n2024-05-18T01:30:00Z,2024-05-18T00:00:00Z\n"


def test_week_buckets_start_on_thursday_and_15m():
    assert run("7d", "ts\n2024-05-17T13:47:29Z\n").outputs["o.csv"] == \
        "ts,bucket_start\n2024-05-17T13:47:29Z,2024-05-16T00:00:00Z\n"
    assert run("15m", "ts\n2024-05-17T13:47:29Z\nNULL\n").outputs["o.csv"] == \
        "ts,bucket_start\n2024-05-17T13:47:29Z,2024-05-17T13:45:00Z\n,\n"


def test_bad_size_and_type():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"ts": "timestamp", "s": "str"}},
             {"id": "b", "op": "bucket", "ts": "ts", "size": "2d"}]
    assert [i.code for i in ff.Pipeline({"steps": steps}, Clock()).validate()] == ["BAD_STEP"]
    steps[1] = {"id": "b", "op": "bucket", "ts": "s", "size": "1d"}
    assert [i.code for i in ff.Pipeline({"steps": steps}, Clock()).validate()] == ["BAD_TYPE"]
