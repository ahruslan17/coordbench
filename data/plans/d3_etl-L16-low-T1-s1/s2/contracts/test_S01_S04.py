"""Boundary tests S01 (reader framework, engine precheck, read_csv) -> S04 (glob)."""
import datetime
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402
from sensorium.readers import resolve_paths  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}
R = {"id": "r", "op": "read_csv", "path": "p/*.csv", "schema": {"id": "int", "name": "str"}}


def run(steps, inputs, state=None, **top):
    d = {"steps": steps, "max_reject_ratio": 1.0}
    d.update(top)
    return sensorium.Pipeline(d, Clock(), state).run(inputs)


def rep(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def rej(res):
    return [(r.step, r.source, r.line, r.code) for r in res.rejects]


def test_resolve_paths_code_point_order_and_no_slash_crossing():
    inputs = {"p/b.csv": "", "p/a.csv": "", "p/B.csv": "", "p/sub/c.csv": "", "q/a.csv": ""}
    assert resolve_paths("p/*.csv", inputs) == ["p/B.csv", "p/a.csv", "p/b.csv"]
    assert resolve_paths("p/a.csv", inputs) == ["p/a.csv"]
    assert resolve_paths("p/zz.csv", inputs) == []


def test_resolve_paths_other_chars_literal():
    assert resolve_paths("x[1]*", {"x[1]a": "", "x1a": ""}) == ["x[1]a"]
    assert resolve_paths("a?.csv", {"ab.csv": ""}) == []


def test_missing_input_single_issue_with_reader_id():
    with pytest.raises(sensorium.PipelineError) as e:
        run([R, W], {"other.csv": "id,name\n"})
    assert [(i.code, i.step) for i in e.value.issues] == [("MISSING_INPUT", "r")]


def test_concatenation_sources_and_line_numbers():
    res = run([R, W], {"p/b.csv": "name,id\nb,x\nc,3\n", "p/a.csv": "id,name\n1,a\n"})
    assert res.outputs["out.csv"] == "id,name\n1,a\n3,c\n"
    assert rej(res) == [("r", "p/b.csv", 2, "BAD_VALUE")]
    assert rep(res)[0] == ("r", 3, 2, 2, 0, 1)


def test_missing_column_only_in_one_file():
    res = run([R, W], {"p/a.csv": "id,name\n1,a\n", "p/b.csv": "id\n2\n"})
    assert res.outputs["out.csv"] == "id,name\n1,a\n"
    assert rej(res) == [("r", "p/b.csv", 2, "MISSING_COLUMN")]
