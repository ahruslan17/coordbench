"""Boundary tests s01_s21: core reject/warn channels <-> check."""
import datetime

import sensorium

UTC = datetime.timezone.utc


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)

    def now(self):
        return self._now


def run(steps, inputs, clock=None, state=None, **top):
    return sensorium.Pipeline({"steps": steps, **top}, clock or Clock(), state).run(inputs)


def report(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def rejects(res):
    return [(r.step, r.source, r.line, r.code) for r in res.rejects]


def pipeline(schema, rules):
    return [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema},
            {"id": "c", "op": "check", "rules": rules},
            {"id": "w", "op": "write_csv", "path": "out.csv"}]


def test_unique_ignores_nulls_and_defaults_to_error():
    res = run(pipeline({"id": "int", "v": "str"}, [{"col": "v", "rule": "unique"}]),
              {"a.csv": "id,v\n1,a\n2,\n3,a\n4,\n"}, max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == "id,v\n1,a\n2,\n4,\n"
    assert rejects(res) == [("c", "a.csv", 4, "CHECK_UNIQUE")]
    assert report(res)[1] == ("c", 4, 3, 3, 0, 1)


def test_unique_sees_rows_rejected_by_other_rules():
    res = run(pipeline({"k": "str", "v": "int"},
                       [{"col": "v", "rule": "range", "max": 5}, {"col": "k", "rule": "unique"}]),
              {"a.csv": "k,v\na,9\na,1\n"}, max_reject_ratio=1.0)
    assert rejects(res) == [("c", "a.csv", 2, "CHECK_RANGE"), ("c", "a.csv", 3, "CHECK_UNIQUE")]


def test_regex_is_fullmatch():
    res = run(pipeline({"code": "str"}, [{"col": "code", "rule": "regex", "pattern": "[a-z]+[0-9]"}]),
              {"a.csv": "code\nab1\nab12\n"}, max_reject_ratio=1.0)
    assert rejects(res) == [("c", "a.csv", 3, "CHECK_REGEX")]


def test_decimal_range_with_string_bound():
    res = run(pipeline({"v": "decimal"}, [{"col": "v", "rule": "range", "max": "10.0"}]),
              {"a.csv": "v\n10.5\n9.99\n10.0\n"}, max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == "v\n9.99\n10.0\n"
    assert rejects(res) == [("c", "a.csv", 2, "CHECK_RANGE")]


def test_warnings_use_rule_names_and_null_only_violates_not_null():
    res = run(pipeline({"id": "int", "v": "int"},
                       [{"col": "v", "rule": "not_null", "level": "warn"},
                        {"col": "v", "rule": "range", "min": 0, "level": "warn"}]),
              {"a.csv": "id,v\n1,\n"})
    assert res.outputs["out.csv"] == "id,v\n1,\n"
    assert [(w.step, w.source, w.line, w.rule) for w in res.warnings] == [("c", "a.csv", 2, "not_null")]


def test_rejected_row_records_no_warnings():
    res = run(pipeline({"v": "int"},
                       [{"col": "v", "rule": "range", "max": 5}, {"col": "v", "rule": "range", "max": 3, "level": "warn"}]),
              {"a.csv": "v\n9\n4\n"}, max_reject_ratio=1.0)
    assert rejects(res) == [("c", "a.csv", 2, "CHECK_RANGE")]
    assert [(w.line, w.rule) for w in res.warnings] == [(3, "range")]


def test_check_validation():
    def codes(schema, rules):
        return [i.code for i in sensorium.Pipeline({"steps": pipeline(schema, rules)}, Clock()).validate()]
    assert codes({"v": "int"}, [{"col": "v", "rule": "email"}]) == ["BAD_STEP"]
    assert codes({"v": "int"}, [{"col": "v", "rule": "not_null", "level": "fatal"}]) == ["BAD_STEP"]
    assert codes({"v": "str"}, [{"col": "v", "rule": "range", "min": 0}]) == ["BAD_TYPE"]
    assert codes({"v": "str"}, [{"col": "v", "rule": "regex", "pattern": "("}]) == ["BAD_STEP"]
    assert codes({"v": "int"}, [{"col": "zz", "rule": "not_null"}]) == ["UNKNOWN_COLUMN"]
