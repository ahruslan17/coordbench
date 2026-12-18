"""Boundary tests S01 -> S06 (primary keys in finish_reader)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


def run(steps, inputs):
    return freightflow.Pipeline({"steps": steps}, Clock()).run(inputs)


def rep(res):
    return [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report]


def reader(**kw):
    step = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "name": "str"}, "key": ["id"]}
    step.update(kw)
    return step


W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def test_default_first_with_null_key():
    res = run([reader(), W], {"a.csv": "id,name\n1,a\n1,b\n2,c\n,d\n"})
    assert res.outputs["out.csv"] == "id,name\n1,a\n2,c\n"
    assert [(x.line, x.code) for x in res.rejects] == [(5, "NULL_KEY")]
    assert rep(res) == [("r", 4, 2, 2, 1, 1), ("w", 2, 2, 2, 0, 0)]


def test_last_keeps_position_of_last():
    res = run([reader(on_duplicate="last"), W], {"a.csv": "id,name\n1,a\n2,c\n1,b\n"})
    assert res.outputs["out.csv"] == "id,name\n2,c\n1,b\n"
    assert rep(res)[0] == ("r", 3, 2, 2, 1, 0)


def test_reject_policy():
    res = run([reader(on_duplicate="reject"), W], {"a.csv": "id,name\n1,a\n1,b\n1,c\n"})
    assert res.outputs["out.csv"] == "id,name\n1,a\n"
    assert [(x.step, x.source, x.line, x.code) for x in res.rejects] == [
        ("r", "a.csv", 3, "DUPLICATE_KEY"), ("r", "a.csv", 4, "DUPLICATE_KEY")]


def test_read_fixed_uses_the_same_hook():
    fields = [{"name": "id", "start": 0, "width": 1, "type": "int"}, {"name": "c", "start": 1, "width": 1, "type": "str"}]
    res = run([{"id": "r", "op": "read_fixed", "path": "a.txt", "fields": fields, "key": ["id"]}, W],
              {"a.txt": "1a\n1b\n2c\n"})
    assert res.outputs["out.csv"] == "id,c\n1,a\n2,c\n"


def test_unknown_key_column():
    p = freightflow.Pipeline({"steps": [reader(key=["nope"])]}, Clock())
    assert [i.code for i in p.validate()] == ["UNKNOWN_COLUMN"]
