"""Boundary tests R24 (engine core) -> R03 (glob input paths)."""
import datetime as _dt

import pytest

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def pipeline(path):
    steps = [{"id": "r", "op": "read_csv", "path": path, "schema": {"id": "int", "name": "str"}},
             {"id": "w", "op": "write_csv", "path": "o.csv"}]
    return ff.Pipeline({"steps": steps}, Clock())


def test_code_point_order_per_file_headers_and_reject_source():
    inputs = {"p/b.csv": "name,id\nb,2\nq,x\n", "p/B.csv": "id,name\n1,B\n",
              "p/sub/c.csv": "id,name\n9,z\n", "p/a.txt": "id,name\n8,t\n"}
    res = pipeline("p/*.csv").run(inputs)
    assert res.outputs["o.csv"] == "id,name\n1,B\n2,b\n"
    assert [(x.source, x.line, x.code) for x in res.rejects] == [("p/b.csv", 3, "BAD_VALUE")]
    r = res.report[0]
    assert (r.rows_in, r.rows_out, r.rejected) == (3, 2, 1)


def test_no_match_raises_missing_input_with_reader_step():
    with pytest.raises(ff.PipelineError) as exc:
        pipeline("p/*.csv").run({"q/a.csv": "id,name\n"})
    assert [(i.code, i.step) for i in exc.value.issues] == [("MISSING_INPUT", "r")]


def test_dot_is_literal_in_glob():
    res = pipeline("p/*.csv").run({"p/axcsv": "id,name\n5,n\n", "p/a.csv": "id,name\n1,a\n"})
    assert res.outputs["o.csv"] == "id,name\n1,a\n"
