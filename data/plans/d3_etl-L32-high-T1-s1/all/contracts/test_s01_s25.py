"""Boundary tests s01_s25: core writer pattern <-> write_jsonl."""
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


def test_columns_subset_order_non_ascii_and_pass_through():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"i": "int", "s": "str"}},
             {"id": "j", "op": "write_jsonl", "path": "out.jsonl", "columns": ["s", "i"]},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.csv": "i,s\n1,é\n"})
    assert res.outputs["out.jsonl"] == '{"s":"é","i":1}\n'
    assert res.outputs["out.csv"] == "i,s\n1,é\n"
    assert report(res)[1] == ("j", 1, 1, 1, 0, 0)


def test_offsetless_timestamp_written_in_utc():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"t": "timestamp"}},
             {"id": "j", "op": "write_jsonl", "path": "out.jsonl"}]
    res = run(steps, {"a.csv": "t\n2024-07-01T08:00:00\n"})
    assert res.outputs["out.jsonl"] == '{"t":"2024-07-01T12:00:00Z"}\n'


def test_nest_groups_dotted_columns():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"a.b": "int", "a.c": "decimal", "d": "str"}},
             {"id": "j", "op": "write_jsonl", "path": "out.jsonl", "nest": True}]
    res = run(steps, {"a.csv": "a.b,a.c,d\n1,2.0,x\n"})
    assert res.outputs["out.jsonl"] == '{"a":{"b":1,"c":"2.0"},"d":"x"}\n'


def test_nest_conflict_is_bad_step():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"a": "int", "a.b": "int"}},
             {"id": "j", "op": "write_jsonl", "path": "out.jsonl", "nest": True}]
    assert [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()] == ["BAD_STEP"]
