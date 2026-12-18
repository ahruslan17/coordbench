"""Boundary tests s01_s15: core engine -> check and warnings."""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    def now(self):
        return self._now


def run(steps, inputs, clock=None, state=None):
    return sensorium.Pipeline({"steps": steps}, clock or Clock(), state).run(inputs)


def rep(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def rej(res):
    return [(r.step, r.source, r.line, r.code) for r in res.rejects]


def validate(steps):
    return [(i.code, i.step) for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def pipeline(schema, rules):
    return [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema},
        {"id": "c", "op": "check", "rules": rules},
        {"id": "w", "op": "write_csv", "path": "out.csv"},
    ]


def test_regex_unique_warn_and_null_semantics():
    rules = [
        {"col": "code", "rule": "regex", "pattern": "[A-Z]{2}"},
        {"col": "code", "rule": "unique", "level": "warn"},
        {"col": "v", "rule": "range", "min": 0, "level": "warn"},
    ]
    res = run(pipeline({"code": "str", "v": "int"}, rules), {"a.csv": "code,v\nAB,1\nABC,2\nAB,-1\n,5\nCD,\n"})
    assert res.outputs["out.csv"] == "code,v\nAB,1\nAB,-1\n,5\nCD,\n"
    assert rej(res) == [("c", "a.csv", 3, "CHECK_REGEX")]
    assert [(w.step, w.source, w.line, w.rule) for w in res.warnings] == [
        ("c", "a.csv", 4, "unique"), ("c", "a.csv", 4, "range")]
    assert rep(res)[1] == ("c", 5, 4, 4, 0, 1)


def test_unique_error_rejects_later_occurrences():
    res = run(pipeline({"x": "int"}, [{"col": "x", "rule": "unique"}]), {"a.csv": "x\n1\n1\n1\n"})
    assert res.outputs["out.csv"] == "x\n1\n"
    assert [r.code for r in res.rejects] == ["CHECK_UNIQUE", "CHECK_UNIQUE"]


def test_check_validation():
    assert validate(pipeline({"x": "int"}, [{"col": "x", "rule": "between"}])) == [("BAD_STEP", "c")]
    assert validate(pipeline({"x": "int"}, [{"col": "x", "rule": "regex", "pattern": "1"}])) == [("BAD_TYPE", "c")]
    assert validate(pipeline({"x": "int"}, [{"col": "x", "rule": "range", "min": "0"}])) == [("BAD_TYPE", "c")]
    assert validate(pipeline({"x": "int"}, [{"col": "zz", "rule": "not_null"}])) == [("UNKNOWN_COLUMN", "c")]
