"""Boundary tests R24 (engine core) -> R05 (schema evolution)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def run(extra, text):
    step = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "n": "int", "s": "str"}}
    step.update(extra)
    steps = [step, {"id": "w", "op": "write_csv", "path": "o.csv"}]
    return ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": text})


def test_default_is_parsed_with_column_type_and_missing_without_default_is_null():
    res = run({"defaults": {"n": "7"}}, "id\n1\n2\n")
    assert res.outputs["o.csv"] == "id,n,s\n1,7,\n2,7,\n"
    assert res.rejects == []


def test_extra_column_error_rejects_every_record_before_bad_row():
    res = run({"on_extra": "error"}, "id,n,s,x\n1,2,a,b\n1,2\n")
    assert [(x.source, x.line, x.code) for x in res.rejects] == [("a.csv", 2, "EXTRA_COLUMN"), ("a.csv", 3, "EXTRA_COLUMN")]
    r = res.report[0]
    assert (r.rows_in, r.rows_out, r.rejected) == (2, 0, 2)


def test_bad_options_are_validation_issues():
    def codes(extra):
        step = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}}
        step.update(extra)
        return [i.code for i in ff.Pipeline({"steps": [step]}, Clock()).validate()]
    assert codes({"defaults": {"zz": "1"}}) == ["UNKNOWN_COLUMN"]
    assert codes({"defaults": {"id": "x"}}) == ["BAD_TYPE"]
    assert codes({"on_extra": "maybe"}) == ["BAD_STEP"]
