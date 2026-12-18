"""Boundary tests s02_s06: read_jsonl <-> schema evolution."""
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


def rejects(res):
    return [(r.step, r.source, r.line, r.code) for r in res.rejects]


def test_jsonl_default_fills_absent_key_but_not_json_null():
    steps = [{"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"id": "int", "s": "str"},
              "defaults": {"s": "d"}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.jsonl": '{"id":1}\n{"id":2,"s":null}\n'})
    assert res.outputs["out.csv"] == "id,s\n1,d\n2,\n"


def test_jsonl_on_extra_error_uses_flattened_keys():
    steps = [{"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"id": "int"}, "on_extra": "error"},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.jsonl": '{"id":1,"x":{"y":2}}\n{"id":2}\n'}, max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == "id\n2\n"
    assert rejects(res) == [("r", "a.jsonl", 1, "EXTRA_COLUMN")]
    assert report(res)[0] == ("r", 2, 1, 1, 0, 1)
