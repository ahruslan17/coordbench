"""Boundary tests s01_s04: core reader/engine <-> glob resolution."""
import datetime

import pytest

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


STEPS = [{"id": "r", "op": "read_csv", "path": "p/*.csv", "schema": {"id": "int"}},
         {"id": "w", "op": "write_csv", "path": "out.csv"}]


def test_reject_source_names_actual_file_and_rows_in_sums_files():
    res = run(STEPS, {"p/a.csv": "id\n1\n", "p/b.csv": "id\n2\nx\n"}, max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == "id\n1\n2\n"
    assert rejects(res) == [("r", "p/b.csv", 3, "BAD_VALUE")]
    assert report(res)[0] == ("r", 3, 2, 2, 0, 1)


def test_star_does_not_cross_slash_and_order_is_code_point():
    res = run(STEPS, {"p/a.csv": "id\n2\n", "p/B.csv": "id\n1\n", "p/sub/c.csv": "id\n9\n", "q/a.csv": "id\n8\n"})
    assert res.outputs["out.csv"] == "id\n1\n2\n"


def test_exact_path_missing_raises_missing_input_before_running():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    with pytest.raises(sensorium.PipelineError) as exc:
        run(steps, {"b.csv": "id\n1\n"})
    assert [(i.code, i.step) for i in exc.value.issues] == [("MISSING_INPUT", "r")]


def test_glob_without_match_raises_missing_input():
    with pytest.raises(sensorium.PipelineError) as exc:
        run(STEPS, {"p/a.txt": "id\n1\n"})
    assert [(i.code, i.step) for i in exc.value.issues] == [("MISSING_INPUT", "r")]
