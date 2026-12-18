"""Boundary tests S07 (reader hooks / keys) -> S16 (incremental)."""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}
SCHEMA = {"id": "int", "ts": "timestamp"}


def run(steps, inputs, state=None, **top):
    d = {"steps": steps, "max_reject_ratio": 1.0}
    d.update(top)
    return sensorium.Pipeline(d, Clock(), state).run(inputs)


def rep(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def codes(steps):
    return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def test_reader_params_and_hook_priority():
    from sensorium.ops import READER_HOOKS, READER_PARAMS
    assert {"key", "on_duplicate", "incremental"} <= READER_PARAMS
    assert sorted(p for p, _ in READER_HOOKS)[:2] == [10, 20]


def test_watermark_filter_runs_before_duplicate_detection():
    r = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": SCHEMA, "key": ["id"],
         "on_duplicate": "reject", "incremental": {"column": "ts"}}
    state = {}
    run([r, W], {"a.csv": "id,ts\n1,2024-01-01T01:00:00Z\n"}, state)
    res = run([r, W], {"a.csv": "id,ts\n1,2024-01-01T01:00:00Z\n1,2024-01-01T02:00:00Z\n"}, state)
    assert res.outputs["out.csv"] == "id,ts\n1,2024-01-01T02:00:00Z\n"
    assert res.rejects == []
    assert rep(res)[0] == ("r", 2, 1, 1, 1, 0)


def test_glob_and_offsetless_watermark_in_utc():
    r = {"id": "r", "op": "read_csv", "path": "p/*.csv", "schema": SCHEMA, "incremental": {"column": "ts"}}
    state = {}
    res = run([r, W], {"p/a.csv": "id,ts\n1,2024-01-01T05:30:00\n", "p/b.csv": "id,ts\n2,2024-01-01T01:00:00Z\n"}, state)
    assert rep(res)[0] == ("r", 2, 2, 2, 0, 0)
    res = run([r, W], {"p/c.csv": "id,ts\n3,2024-01-01T01:00:00Z\n4,2024-01-01T06:30:00+05:30\n5,2024-01-01T01:00:01Z\n"}, state)
    assert res.outputs["out.csv"] == "id,ts\n5,2024-01-01T01:00:01Z\n"


def test_incremental_on_jsonl_and_validation():
    r = {"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"v": "int"}, "incremental": {"column": "v"}}
    state = {}
    run([r, W], {"a.jsonl": '{"v":1}\n{"v":3}\n'}, state)
    res = run([r, W], {"a.jsonl": '{"v":2}\n{"v":4}\n{}\n'}, state)
    assert res.outputs["out.csv"] == "v\n4\n"
    assert rep(res)[0] == ("r", 3, 1, 1, 2, 0)
    base = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "s": "str"}}
    assert codes([dict(base, incremental={"column": "zz"})]) == ["UNKNOWN_COLUMN"]
    assert codes([dict(base, incremental={"column": "s"})]) == ["BAD_TYPE"]
    assert codes([dict(base, incremental={"col": "id"})]) == ["BAD_STEP"]
