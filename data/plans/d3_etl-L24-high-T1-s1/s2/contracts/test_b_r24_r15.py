"""Boundary tests R24 (engine core) -> R15 (lookup)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def steps(default, table_schema=None):
    return [{"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int", "code": "str"}},
            {"id": "t", "op": "read_csv", "path": "t.csv", "schema": table_schema or {"from": "str", "to": "int"}},
            {"id": "k", "op": "lookup", "input": "l", "table": "t", "column": "code", "output": "score",
             "default": default},
            {"id": "w", "op": "write_csv", "path": "o.csv"}]


def test_first_match_and_null_from_never_matches():
    res = ff.Pipeline({"steps": steps(-1)}, Clock()).run(
        {"l.csv": "id,code\n1,a\n2,\n", "t.csv": "from,to\n,5\na,1\na,2\n"})
    assert res.outputs["o.csv"] == "id,code,score\n1,a,1\n2,,-1\n"


def test_type_checks_at_validation():
    assert [i.code for i in ff.Pipeline({"steps": steps("x")}, Clock()).validate()] == ["BAD_TYPE"]
    assert [i.code for i in ff.Pipeline({"steps": steps(0, {"from": "int", "to": "int"}), }, Clock()).validate()] == ["BAD_TYPE"]
    assert [i.code for i in ff.Pipeline({"steps": steps(0, {"key": "str", "to": "int"})}, Clock()).validate()] == ["UNKNOWN_COLUMN"]
