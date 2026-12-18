"""Boundary tests s28_s30: incremental watermark <-> grace window."""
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


def steps(schema=None, **params):
    reader = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema or {"ts": "timestamp", "v": "int"}}
    reader.update(params)
    return [reader, {"id": "w", "op": "write_csv", "path": "out.csv"}]


GRACE = {"incremental": {"column": "ts"}, "grace": "6h"}


def test_first_run_emits_everything_and_rerun_keeps_watermark():
    state = {}
    res = run(steps(**GRACE), {"a.csv": "ts,v\n2024-05-11T12:00:00Z,1\n,2\n"}, state=state)
    assert res.outputs["out.csv"] == "ts,v\n2024-05-11T12:00:00Z,1\n"
    assert report(res)[0] == ("r", 2, 1, 1, 1, 0)
    for _ in range(2):
        res = run(steps(**GRACE), {"a.csv": "ts,v\n2024-05-11T10:00:00Z,3\n"}, state=state)
        assert res.outputs["out.csv"] == "ts,v\n2024-05-11T10:00:00Z,3\n"


def test_grace_validation():
    def codes(s):
        return [i.code for i in sensorium.Pipeline({"steps": s}, Clock()).validate()]
    assert codes(steps(grace="6h")) == ["BAD_STEP"]
    assert codes(steps(incremental={"column": "ts"}, grace="6x")) == ["BAD_STEP"]
    assert codes(steps(schema={"ts": "int", "v": "int"}, incremental={"column": "ts"}, grace="6h")) == ["BAD_TYPE"]
