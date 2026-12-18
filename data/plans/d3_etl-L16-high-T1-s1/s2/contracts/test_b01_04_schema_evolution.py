"""Boundary tests S01 -> S04 (defaults and on_extra in readers.parse_row)."""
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


W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def test_default_fills_missing_column():
    res = run([{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "name": "str"},
                "defaults": {"name": "x"}}, W], {"a.csv": "id\n1\n2\n"})
    assert res.outputs["out.csv"] == "id,name\n1,x\n2,x\n"
    assert res.rejects == []


def test_missing_column_without_default_is_null():
    res = run([{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "n": "int"}}, W],
              {"a.csv": "id\n1\n"})
    assert res.outputs["out.csv"] == "id,n\n1,\n"


def test_int_default_parsed_with_type():
    res = run([{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "n": "int"},
                "defaults": {"n": "7"}},
               {"id": "f", "op": "filter", "where": {"col": "n", "op": "==", "value": 7}}, W],
              {"a.csv": "id\n1\n"})
    assert res.outputs["out.csv"] == "id,n\n1,7\n"


def test_on_extra_error_rejects_every_row():
    res = run([{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}, "on_extra": "error"}, W],
              {"a.csv": "id,extra\n1,z\n2,y\n"})
    assert res.outputs["out.csv"] == "id\n"
    assert [(x.step, x.source, x.line, x.code) for x in res.rejects] == [
        ("r", "a.csv", 2, "EXTRA_COLUMN"), ("r", "a.csv", 3, "EXTRA_COLUMN")]
    assert rep(res)[0] == ("r", 2, 0, 0, 0, 2)


def test_bad_default_is_bad_type():
    p = freightflow.Pipeline({"steps": [{"id": "r", "op": "read_csv", "path": "a.csv",
                                         "schema": {"id": "int"}, "defaults": {"id": "x"}}]}, Clock())
    assert [i.code for i in p.validate()] == ["BAD_TYPE"]
