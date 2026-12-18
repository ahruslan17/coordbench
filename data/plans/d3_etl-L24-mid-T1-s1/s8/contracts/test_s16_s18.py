"""Boundary tests s16_s18: CSV output options -> partitioned output."""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    def now(self):
        return self._now


def run(steps, inputs, clock=None, state=None):
    return sensorium.Pipeline({"steps": steps}, clock or Clock(), state).run(inputs)


def test_options_apply_to_every_partition_and_columns_drop_partition():
    steps = [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"k": "decimal", "x": "decimal", "s": "str"}},
        {"id": "w", "op": "write_csv", "path": "o/f.csv", "partition_by": "k", "columns": ["s", "k", "x"],
         "delimiter": ";", "quoting": "all", "decimal_sep": ",", "null": "-"},
    ]
    res = run(steps, {"a.csv": "k,x,s\n1.5,2.25,\n0.5,1.0,b\n"})
    assert res.outputs == {
        "o/k=0.5/part.csv": '"s";"x"\n"b";"1,0"\n',
        "o/k=1.5/part.csv": '"s";"x"\n"-";"2,25"\n',
    }
    assert list(res.outputs) == ["o/k=0.5/part.csv", "o/k=1.5/part.csv"]
