"""Boundary tests S03 -> S04 (schema evolution applied per globbed file)."""
import datetime

import freightflow

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def run(steps, inputs):
    return freightflow.Pipeline({"steps": steps, "max_reject_ratio": 1.0}, Clock()).run(inputs)


def test_defaults_per_file():
    steps = [{"id": "r", "op": "read_csv", "path": "p/*.csv", "schema": {"id": "int", "name": "str"},
              "defaults": {"name": "dflt"}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"p/b.csv": "id\n2\n", "p/a.csv": "name,id\nx,1\n"})
    assert res.outputs["out.csv"] == "id,name\n1,x\n2,dflt\n"


def test_extra_error_only_in_offending_file():
    steps = [{"id": "r", "op": "read_csv", "path": "p/*.csv", "schema": {"id": "int"}, "on_extra": "error"},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"p/a.csv": "id\n1\n", "p/b.csv": "id,more\n2,z\n3,z\n"})
    assert res.outputs["out.csv"] == "id\n1\n"
    assert [(x.source, x.line, x.code) for x in res.rejects] == [
        ("p/b.csv", 2, "EXTRA_COLUMN"), ("p/b.csv", 3, "EXTRA_COLUMN")]
    assert (res.report[0].rows_in, res.report[0].rejected) == (3, 2)
