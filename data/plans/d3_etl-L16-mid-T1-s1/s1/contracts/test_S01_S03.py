"""Boundary tests S01 -> S03 (glob resolution used by the core readers)."""
import datetime

import pytest

import freightflow
from freightflow.readers import resolve_paths

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def run(steps, inputs):
    return freightflow.Pipeline({"steps": steps, "max_reject_ratio": 1.0}, Clock()).run(inputs)


def test_resolve_paths_rules():
    inputs = {"p/b.csv": "", "p/a.csv": "", "p/sub/c.csv": "", "p/x.txt": "", "q?.csv": "", "qa.csv": ""}
    assert resolve_paths("p/*.csv", inputs) == ["p/a.csv", "p/b.csv"]
    assert resolve_paths("p/*", inputs) == ["p/a.csv", "p/b.csv", "p/x.txt"]
    assert resolve_paths("q?.csv", inputs) == ["q?.csv"]
    assert resolve_paths("p/a.csv", inputs) == ["p/a.csv"]
    assert resolve_paths("nope.csv", inputs) == []
    # code point order: uppercase before lowercase
    assert resolve_paths("*.csv", {"b.csv": "", "B.csv": "", "a.csv": ""}) == ["B.csv", "a.csv", "b.csv"]


def test_csv_glob_sources_and_lines():
    steps = [{"id": "r", "op": "read_csv", "path": "d/*.csv", "schema": {"id": "int"}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"d/z.csv": "id\n9\nbad\n", "d/a.csv": "id\nx\n1\n"})
    assert res.outputs["out.csv"] == "id\n1\n9\n"
    assert [(x.source, x.line, x.code) for x in res.rejects] == [("d/a.csv", 2, "BAD_VALUE"), ("d/z.csv", 3, "BAD_VALUE")]
    assert (res.report[0].rows_in, res.report[0].rows_out, res.report[0].rejected) == (4, 2, 2)


def test_jsonl_glob():
    steps = [{"id": "r", "op": "read_jsonl", "path": "j/*.jsonl", "schema": {"id": "int"}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"j/2.jsonl": '{"id":2}\n', "j/1.jsonl": '{"id":1}\n'})
    assert res.outputs["out.csv"] == "id\n1\n2\n"


def test_missing_glob_raises_for_first_reader():
    steps = [{"id": "a", "op": "read_csv", "path": "x/*.csv", "schema": {"id": "int"}},
             {"id": "b", "op": "read_csv", "path": "y/*.csv", "schema": {"id": "int"}}]
    with pytest.raises(freightflow.PipelineError) as exc:
        run(steps, {"y/1.csv": "id\n1\n"})
    assert [(i.code, i.step) for i in exc.value.issues] == [("MISSING_INPUT", "a")]
