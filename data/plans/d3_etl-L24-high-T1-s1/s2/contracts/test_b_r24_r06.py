"""Boundary tests R24 (engine core) -> R06 (primary keys)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def run(extra, text):
    step = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "n": "str"}, "key": ["id"]}
    step.update(extra)
    steps = [step, {"id": "w", "op": "write_csv", "path": "o.csv"}]
    return ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": text})


def rep(res):
    return [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report]


def test_first_policy_counts_and_order():
    res = run({"on_duplicate": "first"}, "id,n\n1,a\n2,b\n1,c\nNULL,d\nx,e\n2,f\n")
    assert res.outputs["o.csv"] == "id,n\n1,a\n2,b\n"
    assert sorted((x.line, x.code) for x in res.rejects) == [(5, "NULL_KEY"), (6, "BAD_VALUE")]
    assert rep(res)[0] == ("r", 6, 2, 2, 2, 2)


def test_last_policy_keeps_position_of_last_occurrence():
    res = run({}, "id,n\n1,a\n2,b\n1,c\n")
    assert res.outputs["o.csv"] == "id,n\n2,b\n1,c\n"


def test_bad_policy_and_unknown_key_column():
    p1 = ff.Pipeline({"steps": [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"},
                                 "key": ["id"], "on_duplicate": "newest"}]}, Clock())
    p2 = ff.Pipeline({"steps": [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"},
                                 "key": ["zz"]}]}, Clock())
    assert [i.code for i in p1.validate()] == ["BAD_STEP"]
    assert [i.code for i in p2.validate()] == ["UNKNOWN_COLUMN"]
