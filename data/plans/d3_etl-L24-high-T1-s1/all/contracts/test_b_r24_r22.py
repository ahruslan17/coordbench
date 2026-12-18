"""Boundary tests R24 (engine core) -> R22 (merge writers)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


DEF = {"steps": [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "name": "str"}},
                 {"id": "w", "op": "write_csv", "path": "o.csv", "mode": "merge", "key": ["id"]}]}


def test_null_key_appended_and_duplicate_new_keys_replace_in_place():
    inputs = {"a.csv": "id,name\n2,B\n,n\n5,e\n5,E\n", "o.csv": "id,name\n1,a\n2,b\n"}
    res = ff.Pipeline(DEF, Clock()).run(inputs)
    assert res.outputs["o.csv"] == "id,name\n1,a\n2,B\n,n\n5,E\n"
    w = [x for x in res.report if x.step == "w"][0]
    assert (w.rows_in, w.rows_out) == (4, 4)


def test_merge_without_existing_output_writes_from_scratch_and_is_deterministic():
    inputs = {"a.csv": "id,name\n3,c\n1,a\n"}
    first = ff.Pipeline(DEF, Clock()).run(dict(inputs))
    second = ff.Pipeline(DEF, Clock()).run(dict(inputs))
    assert first.outputs == second.outputs == {"o.csv": "id,name\n3,c\n1,a\n"}


def test_merge_requires_key():
    d = {"steps": [DEF["steps"][0], {"id": "w", "op": "write_csv", "path": "o.csv", "mode": "merge"}]}
    assert [i.code for i in ff.Pipeline(d, Clock()).validate()] == ["BAD_STEP"]
