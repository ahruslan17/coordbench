"""Boundary tests s01_s04: read_csv -> glob paths."""
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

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


def steps_for(pattern):
    return [
        {"id": "r", "op": "read_csv", "path": pattern, "schema": {"id": "int", "name": "str"}},
        {"id": "w", "op": "write_csv", "path": "out.csv"},
    ]


def test_glob_star_does_not_cross_slash_and_sources_are_real_files():
    inputs = {
        "d/b.csv": "id,name\n2,b\nx,y\n",
        "d/sub/c.csv": "id,name\n9,z\n",
        "d/a.csv": "name,id\na,1\n",
    }
    res = run(steps_for("d/*.csv"), inputs)
    assert res.outputs["out.csv"] == "id,name\n1,a\n2,b\n"
    assert rej(res) == [("r", "d/b.csv", 3, "BAD_VALUE")]
    assert rep(res) == [("r", 3, 2, 2, 0, 1), ("w", 2, 2, 2, 0, 0)]


def test_glob_order_is_code_point_order():
    inputs = {"p/a.csv": "id,name\n1,a\n", "p/B.csv": "id,name\n2,B\n"}
    res = run(steps_for("p/*.csv"), inputs)
    assert res.outputs["out.csv"] == "id,name\n2,B\n1,a\n"


def test_glob_other_characters_are_literal():
    inputs = {"d/[ab].csv": "id,name\n5,q\n", "d/a.csv": "id,name\n6,r\n"}
    res = run(steps_for("d/[ab]*"), inputs)
    assert res.outputs["out.csv"] == "id,name\n5,q\n"


def test_glob_without_match_is_missing_input():
    with pytest.raises(sensorium.PipelineError) as exc:
        run(steps_for("none/*.csv"), {"d/a.csv": "id,name\n1,a\n"})
    assert [(i.code, i.step) for i in exc.value.issues] == [("MISSING_INPUT", "r")]
