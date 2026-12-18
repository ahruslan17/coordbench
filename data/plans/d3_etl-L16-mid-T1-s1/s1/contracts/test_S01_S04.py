"""Boundary tests S01 -> S04 (defaults / on_extra on the core readers)."""
import datetime

import freightflow

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def pipeline(steps):
    return freightflow.Pipeline({"steps": steps, "max_reject_ratio": 1.0}, Clock())


def test_csv_missing_column_default_and_null():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv",
              "schema": {"id": "int", "n": "int", "ts": "timestamp", "s": "str"},
              "defaults": {"n": "7", "ts": "2024-07-01T08:00:00"}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = pipeline(steps).run({"a.csv": "id\n1\n"})
    # New York summer time is UTC-4; s has no default -> null; no MISSING_COLUMN
    assert res.outputs["out.csv"] == "id,n,ts,s\n1,7,2024-07-01T12:00:00Z,\n"
    assert res.rejects == []


def test_jsonl_default_only_for_absent_keys_and_extra_error():
    steps = [{"id": "r", "op": "read_jsonl", "path": "a.jsonl", "schema": {"id": "int", "s": "str"},
              "defaults": {"s": "d"}, "on_extra": "error"},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = pipeline(steps).run({"a.jsonl": '{"id":1}\n{"id":2,"s":null}\n{"id":3,"x":{"y":1}}\n'})
    assert res.outputs["out.csv"] == "id,s\n1,d\n2,\n"
    assert [(x.line, x.code) for x in res.rejects] == [(3, "EXTRA_COLUMN")]
    assert "x.y" in res.rejects[0].detail


def test_extra_error_precedence_bad_row_first():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}, "on_extra": "error"}]
    res = pipeline(steps).run({"a.csv": "id,e\n1,2\n1,2,3\n"})
    assert [(x.line, x.code) for x in res.rejects] == [(2, "EXTRA_COLUMN"), (3, "BAD_ROW")]
    r = res.report[0]
    assert (r.rows_in, r.rows_out, r.rejected) == (2, 0, 2)


def test_validation_issues():
    issues = pipeline([{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"},
                        "defaults": {"id": "x", "zz": "1"}, "on_extra": "maybe"}]).validate()
    assert sorted(i.code for i in issues) == ["BAD_STEP", "BAD_TYPE", "UNKNOWN_COLUMN"]
    assert all(i.step == "r" for i in issues)


def test_read_fixed_ignores_options():
    steps = [{"id": "r", "op": "read_fixed", "path": "a.txt", "on_extra": "error", "defaults": {"zz": "1"},
              "fields": [{"name": "id", "start": 0, "width": 1, "type": "int"}]}]
    assert pipeline(steps).validate() == []
