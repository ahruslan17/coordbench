"""Boundary tests R01 (read_jsonl) -> R05 (schema evolution)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def run(extra, text):
    step = {"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"id": "int", "s": "str"}}
    step.update(extra)
    steps = [step, {"id": "w", "op": "write_csv", "path": "o.csv"}]
    return ff.Pipeline({"steps": steps}, Clock()).run({"a.jsonl": text})


def test_default_only_for_absent_key_not_for_json_null():
    res = run({"defaults": {"s": "x"}}, '{"id":1}\n{"id":2,"s":null}\n')
    assert res.outputs["o.csv"] == "id,s\n1,x\n2,\n"


def test_extra_key_error_is_per_object_and_flattened():
    res = run({"on_extra": "error"}, '{"id":1,"a":{"b":2}}\n{"id":2}\n{bad\n')
    assert res.outputs["o.csv"] == "id,s\n2,\n"
    assert [(x.line, x.code) for x in res.rejects] == [(1, "EXTRA_COLUMN"), (3, "BAD_ROW")]
