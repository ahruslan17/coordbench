"""Boundary tests R24 (engine core) -> R16 (split / explode)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def run(step, text):
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "tags": "str"}}, step,
             {"id": "w", "op": "write_csv", "path": "o.csv"}]
    return ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": text})


def test_explode_null_and_counters():
    res = run({"id": "e", "op": "explode", "column": "tags", "sep": "|"}, "id,tags\n1,a|b|c\n2,NULL\n3,\n")
    assert res.outputs["o.csv"] == "id,tags\n1,a\n1,b\n1,c\n2,\n3,\n"
    e = [x for x in res.report if x.step == "e"][0]
    assert (e.rows_in, e.rows_out, e.rows_used, e.filtered, e.rejected) == (3, 5, 3, 0, 0)


def test_split_null_gives_nulls_and_extra_parts_dropped():
    res = run({"id": "s", "op": "split", "column": "tags", "sep": ";", "into": ["a", "b"]}, "id,tags\n1,x;y;z\n2,\n")
    assert res.outputs["o.csv"] == "id,tags,a,b\n1,x;y;z,x,y\n2,,,\n"


def test_split_into_existing_column_is_bad_step():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "tags": "str"}},
             {"id": "s", "op": "split", "column": "tags", "sep": ",", "into": ["id"]}]
    assert [i.code for i in ff.Pipeline({"steps": steps}, Clock()).validate()] == ["BAD_STEP"]
