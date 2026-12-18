"""Boundary tests S03 (read_fixed) -> S04 (glob)."""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}
R = {"id": "r", "op": "read_fixed", "path": "f/*.txt", "fields": [{"name": "id", "start": 0, "width": 2, "type": "int"}]}


def run(steps, inputs, state=None, **top):
    d = {"steps": steps, "max_reject_ratio": 1.0}
    d.update(top)
    return sensorium.Pipeline(d, Clock(), state).run(inputs)


def test_fixed_glob_order_sources_and_lines():
    res = run([R, W], {"f/b.txt": " 3\n4\n", "f/a.txt": " 1\n 2\n"})
    assert res.outputs["out.csv"] == "id\n1\n2\n3\n"
    assert [(x.source, x.line, x.code) for x in res.rejects] == [("f/b.txt", 2, "BAD_ROW")]
    assert res.report[0].rows_in == 4
