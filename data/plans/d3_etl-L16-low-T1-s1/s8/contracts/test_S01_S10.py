"""Boundary tests S01 (core, timestamps) -> S10 (bucket)."""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}
R = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"ts": "timestamp"}}


def run(steps, inputs, state=None, **top):
    d = {"steps": steps, "max_reject_ratio": 1.0}
    d.update(top)
    return sensorium.Pipeline(d, Clock(), state).run(inputs)


def codes(steps):
    return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def bucket(size):
    return {"id": "b", "op": "bucket", "ts": "ts", "size": size}


def out(size, text):
    res = run([R, bucket(size), {"id": "s", "op": "select", "columns": ["bucket_start"]}, W], {"a.csv": "ts\n" + text + "\n"})
    return res.outputs["out.csv"].splitlines()[1]


def test_sizes():
    assert out("15m", "2024-05-17T13:47:29Z") == "2024-05-17T13:45:00Z"
    assert out("1h", "2024-05-17T13:47:29Z") == "2024-05-17T13:00:00Z"
    assert out("7d", "2024-05-17T13:47:29Z") == "2024-05-16T00:00:00Z"


def test_offsetless_input_is_bucketed_in_utc():
    assert out("1d", "2024-05-17T03:00:00") == "2024-05-16T00:00:00Z"
    assert out("1h", "2024-05-17T03:00:00+05:30") == "2024-05-16T21:00:00Z"


def test_before_epoch_floors_down():
    assert out("1d", "1969-12-31T23:59:59Z") == "1969-12-31T00:00:00Z"


def test_validation():
    assert codes([R, bucket("2h")]) == ["BAD_STEP"]
    r2 = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"ts": "str"}}
    assert codes([r2, bucket("1d")]) == ["BAD_TYPE"]
    assert codes([R, dict(bucket("1d"), ts="nope")]) == ["UNKNOWN_COLUMN"]
