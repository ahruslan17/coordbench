"""Boundary tests s03_s04: read_fixed <-> glob resolution."""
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


def test_fixed_glob_concatenates_in_order_with_per_file_lines():
    steps = [{"id": "r", "op": "read_fixed", "path": "f/*.txt",
              "fields": [{"name": "id", "start": 0, "width": 2, "type": "int"}]},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"f/b.txt": " 3\n4\n", "f/a.txt": " 1\n 2\n"}, max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == "id\n1\n2\n3\n"
    assert rejects(res) == [("r", "f/b.txt", 2, "BAD_ROW")]
    assert report(res)[0] == ("r", 4, 3, 3, 0, 1)
