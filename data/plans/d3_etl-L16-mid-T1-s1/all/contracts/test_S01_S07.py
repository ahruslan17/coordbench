"""Boundary tests S01 -> S07 (join)."""
import datetime

import freightflow
from freightflow.registry import OPS

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def pipeline(steps):
    return freightflow.Pipeline({"steps": steps, "max_reject_ratio": 1.0}, Clock())


READERS = [
    {"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int", "v": "str"}},
    {"id": "rr", "op": "read_csv", "path": "r.csv", "schema": {"id": "int", "v": "str", "w": "decimal"}},
]
INPUTS = {"l.csv": "id,v\n2,b\n1,a\n,n\n3,c\n", "r.csv": "id,v,w\n1,x,1.0\n2,y,2.0\n1,z,3.0\n,q,9.0\n"}


def test_refs_declared():
    assert OPS["join"].refs({"right": "rr"}) == ["rr"]


def test_inner_order_multi_match_and_null_keys():
    steps = READERS + [{"id": "j", "op": "join", "input": "l", "right": "rr", "on": [["id", "id"]], "how": "inner",
                        "suffix": "_R"},
                       {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = pipeline(steps).run(INPUTS)
    assert res.outputs["out.csv"] == "id,v,v_R,w\n2,b,y,2.0\n1,a,x,1.0\n1,a,z,3.0\n"
    j = [r for r in res.report if r.step == "j"][0]
    assert (j.rows_in, j.rows_out, j.rows_used, j.filtered, j.rejected) == (4, 3, 2, 2, 0)


def test_left_join_keeps_unmatched():
    steps = READERS + [{"id": "j", "op": "join", "input": "l", "right": "rr", "on": [["id", "id"]], "how": "left"},
                       {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = pipeline(steps).run(INPUTS)
    assert res.outputs["out.csv"] == "id,v,v_r,w\n2,b,y,2.0\n1,a,x,1.0\n1,a,z,3.0\n,n,,\n3,c,,\n"
    j = [r for r in res.report if r.step == "j"][0]
    assert (j.rows_in, j.rows_out, j.rows_used, j.filtered) == (4, 5, 4, 0)


def test_join_validation():
    issues = pipeline(READERS + [{"id": "j", "op": "join", "input": "l", "right": "nope",
                                  "on": [["id", "id"]], "how": "inner"}]).validate()
    assert [(i.code, i.step) for i in issues] == [("UNKNOWN_STEP", "j")]
    issues = pipeline(READERS + [{"id": "j", "op": "join", "input": "l", "right": "rr",
                                  "on": [["v", "w"]], "how": "inner"}]).validate()
    assert [(i.code, i.step) for i in issues] == [("BAD_TYPE", "j")]
    issues = pipeline(READERS + [{"id": "j", "op": "join", "input": "l", "right": "rr",
                                  "on": [["id", "id"]], "how": "outer"}]).validate()
    assert [(i.code, i.step) for i in issues] == [("BAD_STEP", "j")]
