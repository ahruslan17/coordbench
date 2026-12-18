"""Boundary tests S01 (core, warnings plumbing) -> S12 (check)."""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def run(steps, inputs, state=None, **top):
    d = {"steps": steps, "max_reject_ratio": 1.0}
    d.update(top)
    return sensorium.Pipeline(d, Clock(), state).run(inputs)


def rep(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def rej(res):
    return [(r.step, r.source, r.line, r.code) for r in res.rejects]


def codes(steps):
    return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def check(rules):
    return {"id": "c", "op": "check", "rules": rules}


def test_unique_ignores_nulls_and_flags_later_occurrences():
    r = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}}
    res = run([r, check([{"col": "id", "rule": "unique"}]), W], {"a.csv": "id\n1\n2\n1\n\n\n"})
    assert res.outputs["out.csv"] == "id\n1\n2\n\n\n"
    assert rej(res) == [("c", "a.csv", 4, "CHECK_UNIQUE")]
    assert rep(res)[1] == ("c", 5, 4, 4, 0, 1)


def test_regex_fullmatch_and_null_not_violating():
    r = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"s": "str"}}
    res = run([r, check([{"col": "s", "rule": "regex", "pattern": "a+"}]), W], {"a.csv": "s\naa\naab\n\n"})
    assert res.outputs["out.csv"] == "s\naa\n\n"
    assert [x.code for x in res.rejects] == ["CHECK_REGEX"]


def test_warning_objects_and_error_together():
    r = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"v": "int"}}
    rules = [{"col": "v", "rule": "range", "min": 0, "max": 5, "level": "warn"},
             {"col": "v", "rule": "not_null"}]
    res = run([r, check(rules), W], {"a.csv": "v\n9\n\n3\n"})
    assert res.outputs["out.csv"] == "v\n9\n3\n"
    assert [(w.step, w.source, w.line, w.rule) for w in res.warnings] == [("c", "a.csv", 2, "range")]
    assert rej(res) == [("c", "a.csv", 3, "CHECK_NOT_NULL")]
    assert isinstance(res.warnings[0], sensorium.CheckWarning)


def test_decimal_range_bounds():
    r = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"d": "decimal"}}
    res = run([r, check([{"col": "d", "rule": "range", "min": "0.5", "max": 2}]), W], {"a.csv": "d\n0.4\n0.50\n2.0\n2.01\n"})
    assert res.outputs["out.csv"] == "d\n0.50\n2.0\n"


def test_validation():
    r = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"v": "int"}}
    assert codes([r, check([{"col": "v", "rule": "positive"}])]) == ["BAD_STEP"]
    assert codes([r, check([{"col": "zz", "rule": "not_null"}])]) == ["UNKNOWN_COLUMN"]
    assert codes([r, check([{"col": "v", "rule": "not_null", "level": "fatal"}])]) == ["BAD_STEP"]
