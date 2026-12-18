"""Boundary tests R24 (engine core) -> R02 (read_fixed)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


FIELDS = [{"name": "id", "start": 0, "width": 3, "type": "int"},
          {"name": "code", "start": 3, "width": 3, "type": "str"}]


def run(text, fields=FIELDS):
    steps = [{"id": "r", "op": "read_fixed", "path": "a.txt", "fields": fields},
             {"id": "w", "op": "write_csv", "path": "o.csv"}]
    return ff.Pipeline({"steps": steps}, Clock()).run({"a.txt": text})


def test_report_and_rejects_with_core_frame():
    res = run("  1ab \r\n  x cd \n" + " " * 6 + "\n  4\n")
    assert res.outputs["o.csv"] == "id,code\n1,ab\n,\n"
    assert [(x.step, x.source, x.line, x.code) for x in res.rejects] == [
        ("r", "a.txt", 2, "BAD_VALUE"), ("r", "a.txt", 4, "BAD_ROW")]
    assert "id" in res.rejects[0].detail
    r = res.report[0]
    assert (r.rows_in, r.rows_out, r.rejected) == (4, 2, 2)


def test_bad_fields_definition_is_bad_step():
    p = ff.Pipeline({"steps": [{"id": "r", "op": "read_fixed", "path": "a.txt",
                                "fields": [{"name": "id", "start": 0, "width": 0, "type": "int"}]}]}, Clock())
    assert [i.code for i in p.validate()] == ["BAD_STEP"]


def test_null_literal_is_null():
    fields = [{"name": "id", "start": 0, "width": 4, "type": "int"},
              {"name": "code", "start": 4, "width": 3, "type": "str"}]
    res = run("NULLab \n", fields)
    assert res.outputs["o.csv"] == "id,code\n,ab\n"
