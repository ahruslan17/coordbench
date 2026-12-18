"""Boundary tests s04_s28: multi-file readers <-> incremental watermark."""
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


def steps(path="p/*.csv", schema=None, incremental=None):
    return [{"id": "r", "op": "read_csv", "path": path, "schema": schema or {"ts": "timestamp", "v": "int"},
             "incremental": incremental or {"column": "ts"}},
            {"id": "w", "op": "write_csv", "path": "out.csv"}]


def test_watermark_is_max_over_all_glob_files():
    state = {}
    run(steps(), {"p/a.csv": "ts,v\n2024-01-01T00:00:00Z,1\n", "p/b.csv": "ts,v\n2024-01-02T00:00:00Z,2\n"},
        state=state)
    assert "sensorium:watermark:r" in state
    res = run(steps(), {"p/a.csv": "ts,v\n2024-01-01T12:00:00Z,3\n", "p/b.csv": "ts,v\n2024-01-03T00:00:00Z,4\n"},
              state=state)
    assert res.outputs["out.csv"] == "ts,v\n2024-01-03T00:00:00Z,4\n"
    assert report(res)[0] == ("r", 2, 1, 1, 1, 0)


def test_offsetless_watermark_compared_in_utc():
    state = {}
    run(steps(path="a.csv"), {"a.csv": "ts,v\n2024-01-01T00:00:00,1\n"}, state=state)
    res = run(steps(path="a.csv"), {"a.csv": "ts,v\n2024-01-01T04:30:00Z,2\n2024-01-01T05:30:00Z,3\n"}, state=state)
    assert res.outputs["out.csv"] == "ts,v\n2024-01-01T05:30:00Z,3\n"


def test_incremental_validation():
    def codes(s):
        return [i.code for i in sensorium.Pipeline({"steps": s}, Clock()).validate()]
    assert codes(steps(schema={"ts": "str", "v": "int"})) == ["BAD_TYPE"]
    assert codes(steps(incremental={"column": "zz"})) == ["UNKNOWN_COLUMN"]
    assert codes(steps(incremental={"col": "ts"})) == ["BAD_STEP"]
