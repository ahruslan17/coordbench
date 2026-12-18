"""Boundary tests S01 (core/reader framework) -> S02 (read_jsonl)."""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def run(steps, inputs, state=None, **top):
    d = {"steps": steps, "max_reject_ratio": 1.0}
    d.update(top)
    return sensorium.Pipeline(d, Clock(), state).run(inputs)


def rep(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def rej(res):
    return [(r.step, r.source, r.line, r.code) for r in res.rejects]


def codes(steps):
    return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def test_registered_as_reader():
    from sensorium.ops import OPS
    assert OPS["read_jsonl"].reader is True


def test_physical_line_numbers_and_codes():
    r = {"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"id": "int"}}
    res = run([r, W], {"a.jsonl": '{"id":1}\n\n{"id":"x"}\n  \n{bad\n'})
    assert res.outputs["out.csv"] == "id\n1\n"
    assert rej(res) == [("r", "a.jsonl", 3, "BAD_VALUE"), ("r", "a.jsonl", 5, "BAD_ROW")]
    assert "id" in res.rejects[0].detail
    assert rep(res)[0] == ("r", 3, 1, 1, 0, 2)


def test_bool_is_not_int_and_number_is_not_str():
    r = {"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"i": "int", "s": "str"}}
    res = run([r, W], {"a.jsonl": '{"i":true,"s":"a"}\n{"i":1,"s":2}\n{"i":2,"s":"b"}\n'})
    assert res.outputs["out.csv"] == "i,s\n2,b\n"
    assert [x.code for x in res.rejects] == ["BAD_VALUE", "BAD_VALUE"]


def test_offsetless_timestamp_uses_kolkata():
    r = {"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"t": "timestamp"}}
    res = run([r, W], {"a.jsonl": '{"t":"2024-01-01T05:30:00"}\n{"t":"2024-01-01T01:00:00+01:00"}\n'})
    assert res.outputs["out.csv"] == "t\n2024-01-01T00:00:00Z\n2024-01-01T00:00:00Z\n"


def test_bytes_input_and_filter_downstream():
    r = {"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"id": "int"}}
    f = {"id": "f", "op": "filter", "where": {"col": "id", "op": ">=", "value": 2}}
    res = run([r, f, W], {"a.jsonl": b'{"id":1}\n{"id":2}\n'})
    assert res.outputs["out.csv"] == "id\n2\n"


def test_unknown_param_is_bad_step():
    assert "BAD_STEP" in codes([{"id": "r", "op": "read_jsonl", "path": "a", "schema": {"a": "int"}, "delimiter": ";"}])
    assert codes([{"id": "r", "op": "read_jsonl", "path": "a", "schema": {"a": "int"}}]) == []
