"""Boundary tests s01_s06: core reader pipeline <-> schema evolution."""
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


def codes(steps):
    return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def test_missing_column_without_default_is_null():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "name": "str"}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.csv": "id\n1\n"})
    assert res.outputs["out.csv"] == "id,name\n1,\n"
    assert res.rejects == []


def test_default_is_parsed_with_column_type():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "n": "int"}, "defaults": {"n": "7"}},
             {"id": "c", "op": "filter", "where": {"col": "n", "op": "==", "value": 7}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.csv": "id\n1\n"})
    assert res.outputs["out.csv"] == "id,n\n1,7\n"


def test_bad_defaults_are_validation_issues():
    base = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "n": "int"}}
    assert codes([{**base, "defaults": {"n": "x"}}]) == ["BAD_TYPE"]
    assert codes([{**base, "defaults": {"zz": "1"}}]) == ["UNKNOWN_COLUMN"]
    assert codes([{**base, "on_extra": "explode"}]) == ["BAD_STEP"]


def test_extra_column_error_rejects_every_record_before_bad_row():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}, "on_extra": "error"},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.csv": "id,extra\n1,z\n2\n"}, max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == "id\n"
    assert rejects(res) == [("r", "a.csv", 2, "EXTRA_COLUMN"), ("r", "a.csv", 3, "EXTRA_COLUMN")]
    assert report(res)[0] == ("r", 2, 0, 0, 0, 2)
