"""Boundary tests S01 -> S15 (incremental readers)."""
import datetime

import freightflow

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def definition(op="read_csv", path="a.csv"):
    return {"steps": [{"id": "r", "op": op, "path": path, "schema": {"ts": "timestamp", "v": "int"},
                       "incremental": {"column": "ts"}},
                      {"id": "w", "op": "write_csv", "path": "out.csv", "columns": ["v"]}],
            "max_reject_ratio": 1.0}


def counts(res):
    r = res.report[0]
    return (r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected)


def test_watermark_stored_in_utc_and_new_rows_pass():
    state = {}
    first = "ts,v\n2024-01-01T01:00:00+01:00,1\n2024-01-01T02:00:00Z,2\n"
    freightflow.Pipeline(definition(), Clock(), state).run({"a.csv": first})
    assert state["freightflow.watermark.r"] == "2024-01-01T02:00:00Z"
    second = first + "2024-01-01T02:00:01Z,3\nbad,4\n,5\n"
    res = freightflow.Pipeline(definition(), Clock(), state).run({"a.csv": second})
    assert res.outputs["out.csv"] == "v\n3\n"
    assert counts(res) == (5, 1, 1, 3, 1)
    assert state["freightflow.watermark.r"] == "2024-01-01T02:00:01Z"


def test_state_none_is_allowed():
    res = freightflow.Pipeline(definition(), Clock(), None).run({"a.csv": "ts,v\n2024-01-01T00:00:00Z,1\n"})
    assert res.outputs["out.csv"] == "v\n1\n"


def test_jsonl_incremental():
    state = {}
    text = '{"ts":"2024-01-01T00:00:00Z","v":1}\n'
    freightflow.Pipeline(definition("read_jsonl", "a.jsonl"), Clock(), state).run({"a.jsonl": text})
    res = freightflow.Pipeline(definition("read_jsonl", "a.jsonl"), Clock(), state).run({"a.jsonl": text})
    assert counts(res) == (1, 0, 0, 1, 0)


def test_validation():
    d = definition()
    d["steps"][0]["incremental"] = {"column": "nope"}
    assert [(i.code, i.step) for i in freightflow.Pipeline(d, Clock()).validate()] == [("UNKNOWN_COLUMN", "r")]
    d["steps"][0]["incremental"] = {"col": "ts"}
    assert [(i.code, i.step) for i in freightflow.Pipeline(d, Clock()).validate()] == [("BAD_STEP", "r")]
