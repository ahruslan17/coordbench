"""Boundary tests S07 -> S16 (join with a forward right reference)."""
import datetime

import freightflow

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def pipeline(steps):
    return freightflow.Pipeline({"steps": steps, "max_reject_ratio": 1.0}, Clock())


def test_join_right_listed_later():
    steps = [{"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int"}},
             {"id": "j", "op": "join", "input": "l", "right": "rr", "on": [["id", "rid"]], "how": "inner"},
             {"id": "w", "op": "write_csv", "path": "out.csv", "input": "j"},
             {"id": "rr", "op": "read_csv", "path": "r.csv", "schema": {"rid": "int", "d": "str"}}]
    res = pipeline(steps).run({"l.csv": "id\n2\n1\n", "r.csv": "rid,d\n1,x\n2,y\n"})
    assert res.outputs["out.csv"] == "id,d\n2,y\n1,x\n"
    assert [r.step for r in res.report] == ["l", "rr", "j", "w"]
    j = [r for r in res.report if r.step == "j"][0]
    assert j.rows_in == 2


def test_join_right_cycle():
    steps = [{"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int"}},
             {"id": "j", "op": "join", "input": "l", "right": "s", "on": [["id", "id"]], "how": "left"},
             {"id": "s", "op": "select", "input": "j", "columns": ["id"]}]
    issues = pipeline(steps).validate()
    assert [(i.code, i.step) for i in issues] == [("CYCLE", None)]
    assert issues[0].message == "j, s"
