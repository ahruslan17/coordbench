"""Boundary tests S04 (multi-file reader output) -> S07 (primary keys)."""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}
SCHEMA = {"id": "int", "name": "str"}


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


def test_reader_params_registered():
    from sensorium.ops import READER_PARAMS
    assert {"key", "on_duplicate"} <= READER_PARAMS


def test_duplicates_across_glob_files_default_last():
    r = {"id": "r", "op": "read_csv", "path": "p/*.csv", "schema": SCHEMA, "key": ["id"]}
    res = run([r, W], {"p/b.csv": "name,id\nb,1\n", "p/a.csv": "id,name\n1,a\n2,c\n"})
    assert res.outputs["out.csv"] == "id,name\n2,c\n1,b\n"
    assert rep(res)[0] == ("r", 3, 2, 2, 1, 0)


def test_first_policy_and_composite_key():
    r = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"a": "int", "b": "int", "n": "str"},
         "key": ["a", "b"], "on_duplicate": "first"}
    res = run([r, W], {"a.csv": "a,b,n\n1,1,x\n1,2,y\n1,1,z\n"})
    assert res.outputs["out.csv"] == "a,b,n\n1,1,x\n1,2,y\n"


def test_null_key_before_duplicates_and_reject_policy_sources():
    r = {"id": "r", "op": "read_csv", "path": "p/*.csv", "schema": SCHEMA, "key": ["id"], "on_duplicate": "reject"}
    res = run([r, W], {"p/a.csv": "id,name\n1,a\n,b\n", "p/b.csv": "id,name\n,c\n1,d\n"})
    assert res.outputs["out.csv"] == "id,name\n1,a\n"
    assert rej(res) == [("r", "p/a.csv", 3, "NULL_KEY"), ("r", "p/b.csv", 2, "NULL_KEY"),
                        ("r", "p/b.csv", 3, "DUPLICATE_KEY")]


def test_key_on_jsonl_reader():
    r = {"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": SCHEMA, "key": ["id"], "on_duplicate": "reject"}
    res = run([r, W], {"a.jsonl": '{"id":1,"name":"a"}\n\n{"id":1,"name":"b"}\n'})
    assert rej(res) == [("r", "a.jsonl", 3, "DUPLICATE_KEY")]


def test_key_validation():
    base = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": SCHEMA}
    assert codes([dict(base, key=["nope"])]) == ["UNKNOWN_COLUMN"]
    assert codes([dict(base, key=["id"], on_duplicate="newest")]) == ["BAD_STEP"]
    assert codes([dict(base, key=["id"], on_duplicate="first")]) == []
