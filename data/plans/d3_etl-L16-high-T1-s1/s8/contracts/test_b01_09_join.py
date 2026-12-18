"""Boundary tests S01 -> S09 (join op using refs from the engine)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


L = {"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int", "name": "str"}}
W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def run(steps, inputs):
    return freightflow.Pipeline({"steps": steps}, Clock()).run(inputs)


def rep(res):
    return [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report]


def test_inner_join_report():
    rr = {"id": "rr", "op": "read_csv", "path": "r.csv", "schema": {"rid": "int", "dept": "str"}}
    j = {"id": "j", "op": "join", "input": "l", "right": "rr", "on": [["id", "rid"]], "how": "inner"}
    res = run([L, rr, j, W], {"l.csv": "id,name\n1,a\n2,b\n3,c\n", "r.csv": "rid,dept\n1,x\n3,z\n"})
    assert res.outputs["out.csv"] == "id,name,dept\n1,a,x\n3,c,z\n"
    assert rep(res)[2] == ("j", 3, 2, 2, 1, 0)


def test_one_to_many_and_null_key():
    rr = {"id": "rr", "op": "read_csv", "path": "r.csv", "schema": {"rid": "int", "v": "str"}}
    j = {"id": "j", "op": "join", "input": "l", "right": "rr", "on": [["id", "rid"]], "how": "inner"}
    res = run([L, rr, j, W], {"l.csv": "id,name\n1,a\n,b\n", "r.csv": "rid,v\n1,p\n,n\n1,q\n"})
    assert res.outputs["out.csv"] == "id,name,v\n1,a,p\n1,a,q\n"
    assert rep(res)[2] == ("j", 2, 2, 1, 1, 0)


def test_left_join_suffix():
    rr = {"id": "rr", "op": "read_csv", "path": "r.csv", "schema": {"rid": "int", "name": "str"}}
    j = {"id": "j", "op": "join", "input": "l", "right": "rr", "on": [["id", "rid"]], "how": "left"}
    res = run([L, rr, j, W], {"l.csv": "id,name\n1,a\n2,b\n", "r.csv": "rid,name\n1,R\n"})
    assert res.outputs["out.csv"] == "id,name,name_r\n1,a,R\n2,b,\n"


def test_unknown_right_step():
    j = {"id": "j", "op": "join", "input": "l", "right": "nope", "on": [["id", "rid"]], "how": "inner"}
    p = freightflow.Pipeline({"steps": [L, j]}, Clock())
    assert [i.code for i in p.validate()] == ["UNKNOWN_STEP"]
