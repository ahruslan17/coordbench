"""Boundary tests s01_s15: core UTC timestamps <-> bucket."""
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


def pipeline(size, schema=None):
    return [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema or {"ts": "timestamp"}},
            {"id": "b", "op": "bucket", "ts": "ts", "size": size},
            {"id": "w", "op": "write_csv", "path": "out.csv"}]


def test_offsetless_input_is_bucketed_in_utc():
    res = run(pipeline("1h"), {"a.csv": "ts\n2024-01-15T10:20:00\n"})
    assert res.outputs["out.csv"] == "ts,bucket_start\n2024-01-15T15:20:00Z,2024-01-15T15:00:00Z\n"
    assert report(res)[1] == ("b", 1, 1, 1, 0, 0)


def test_quarter_hour_and_pre_epoch_day():
    res = run(pipeline("15m"), {"a.csv": "ts\n2024-05-17T13:47:29Z\n"})
    assert res.outputs["out.csv"] == "ts,bucket_start\n2024-05-17T13:47:29Z,2024-05-17T13:45:00Z\n"
    res = run(pipeline("1d"), {"a.csv": "ts\n1969-12-31T23:59:59Z\n"})
    assert res.outputs["out.csv"] == "ts,bucket_start\n1969-12-31T23:59:59Z,1969-12-31T00:00:00Z\n"


def test_bucket_validation():
    def codes(steps):
        return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]
    assert codes(pipeline("1h", schema={"ts": "int"})) == ["BAD_TYPE"]
    assert codes(pipeline("2h")) == ["BAD_STEP"]
