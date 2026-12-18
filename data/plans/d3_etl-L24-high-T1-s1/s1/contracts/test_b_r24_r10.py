"""Boundary tests R24 (engine core) -> R10 (dedupe)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def run(keep, text):
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"k": "str", "v": "int"}},
             {"id": "d", "op": "dedupe", "key": ["k"], "keep": keep},
             {"id": "w", "op": "write_csv", "path": "o.csv"}]
    return ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": text})


def test_min_ignores_null_ties_keep_earliest_and_counts():
    res = run({"min": "v"}, "k,v\na,\nb,1\na,2\na,2\n,0\n,0\n")
    assert res.outputs["o.csv"] == "k,v\na,2\nb,1\n,0\n,0\n"
    r = [x for x in res.report if x.step == "d"][0]
    assert (r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) == (6, 4, 4, 2, 0)


def test_all_null_group_keeps_first_and_last_policy_position():
    assert run({"max": "v"}, "k,v\na,\na,\n").outputs["o.csv"] == "k,v\na,\n"
    assert run("last", "k,v\na,1\nb,2\na,3\n").outputs["o.csv"] == "k,v\na,3\nb,2\n"
