"""Boundary tests S01 -> S08 (bucket)."""
import datetime

import freightflow

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def pipeline(steps):
    return freightflow.Pipeline({"steps": steps, "max_reject_ratio": 1.0}, Clock())


def bucket(size, text):
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"ts": "timestamp"}},
             {"id": "b", "op": "bucket", "ts": "ts", "size": size},
             {"id": "w", "op": "write_csv", "path": "out.csv", "columns": ["bucket_start"]}]
    return pipeline(steps).run({"a.csv": "ts\n" + text})


def test_sizes_in_utc():
    assert bucket("15m", "2024-05-17T13:47:29Z\n").outputs["out.csv"] == "bucket_start\n2024-05-17T13:45:00Z\n"
    assert bucket("1h", "2024-05-17T13:47:29+05:30\n").outputs["out.csv"] == "bucket_start\n2024-05-17T08:00:00Z\n"
    # offset-less: New York summer (UTC-4): 22:30 local = 02:30Z next day
    assert bucket("1d", "2024-05-17T22:30:00\n").outputs["out.csv"] == "bucket_start\n2024-05-18T00:00:00Z\n"


def test_before_epoch_floors_down_and_report():
    res = bucket("7d", "1969-12-31T23:59:59Z\n\n")
    assert res.outputs["out.csv"] == "bucket_start\n1969-12-25T00:00:00Z\n\n"
    b = [r for r in res.report if r.step == "b"][0]
    assert (b.rows_in, b.rows_out, b.rows_used, b.filtered, b.rejected) == (2, 2, 2, 0, 0)


def test_validation():
    base = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"ts": "timestamp", "s": "str"}}]
    assert [(i.code, i.step) for i in pipeline(base + [{"id": "b", "op": "bucket", "ts": "ts", "size": "2h"}]).validate()] == [("BAD_STEP", "b")]
    assert [(i.code, i.step) for i in pipeline(base + [{"id": "b", "op": "bucket", "ts": "s", "size": "1h"}]).validate()] == [("BAD_TYPE", "b")]
    assert [(i.code, i.step) for i in pipeline(base + [{"id": "b", "op": "bucket", "ts": "zz", "size": "1h"}]).validate()] == [("UNKNOWN_COLUMN", "b")]
