"""Boundary tests R24 (engine core) -> R08 (join)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def run(how, left, right, order_right_first=False):
    rd = {"id": "rr", "op": "read_csv", "path": "r.csv", "schema": {"rid": "int", "v": "str"}}
    ld = {"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int", "v": "str"}}
    j = {"id": "j", "op": "join", "input": "l", "right": "rr", "on": [["id", "rid"]], "how": how}
    w = {"id": "w", "op": "write_csv", "path": "o.csv", "input": "j"}
    steps = [j, w, ld, rd] if order_right_first else [ld, rd, j, w]
    return ff.Pipeline({"steps": steps}, Clock()).run({"l.csv": left, "r.csv": right})


def rep(res):
    return {x.step: (x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report}


def test_null_keys_never_match_and_match_order():
    res = run("inner", "id,v\n1,a\n,b\n2,c\n", "rid,v\n1,x\n,y\n1,z\n")
    assert res.outputs["o.csv"] == "id,v,v_r\n1,a,x\n1,a,z\n"
    assert rep(res)["j"] == (3, 2, 1, 2, 0)


def test_left_join_with_forward_references():
    res = run("left", "id,v\n1,a\n,b\n", "rid,v\n1,x\n", order_right_first=True)
    assert res.outputs["o.csv"] == "id,v,v_r\n1,a,x\n,b,\n"
    assert [x.step for x in res.report] == ["l", "rr", "j", "w"]
    assert rep(res)["j"] == (2, 2, 2, 0, 0)


def test_type_mismatch_is_bad_type():
    steps = [{"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int"}},
             {"id": "rr", "op": "read_csv", "path": "r.csv", "schema": {"rid": "str"}},
             {"id": "j", "op": "join", "input": "l", "right": "rr", "on": [["id", "rid"]], "how": "inner"}]
    assert [i.code for i in ff.Pipeline({"steps": steps}, Clock()).validate()] == ["BAD_TYPE"]
