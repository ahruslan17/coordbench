"""Boundary tests R24 (engine core) -> R17 (check)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def run(rules, text):
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "name": "str"}},
             {"id": "c", "op": "check", "rules": rules},
             {"id": "w", "op": "write_csv", "path": "o.csv"}]
    return ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": text})


def test_nulls_only_violate_not_null_and_unique_ignores_nulls():
    rules = [{"col": "name", "rule": "unique"},
             {"col": "name", "rule": "regex", "pattern": "[a-z]+"},
             {"col": "id", "rule": "not_null", "level": "warn"}]
    res = run(rules, "id,name\n1,ab\n,\n3,\n4,ab\n5,A1\n")
    assert res.outputs["o.csv"] == "id,name\n1,ab\n,\n3,\n"
    assert [(x.step, x.source, x.line, x.code) for x in res.rejects] == [
        ("c", "a.csv", 5, "CHECK_UNIQUE"), ("c", "a.csv", 6, "CHECK_REGEX")]
    assert [(w.step, w.source, w.line, w.rule) for w in res.warnings] == [("c", "a.csv", 3, "not_null")]


def test_rule_validation():
    def codes(rules):
        steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}},
                 {"id": "c", "op": "check", "rules": rules}]
        return [i.code for i in ff.Pipeline({"steps": steps}, Clock()).validate()]
    assert codes([{"col": "zz", "rule": "not_null"}]) == ["UNKNOWN_COLUMN"]
    assert codes([{"col": "id", "rule": "between"}]) == ["BAD_STEP"]
    assert codes([{"col": "id", "rule": "range", "min": "a"}]) == ["BAD_TYPE"]
