"""Boundary tests s14_s31: pivot/unpivot schemas <-> explain."""
import datetime

import sensorium

UTC = datetime.timezone.utc


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)

    def now(self):
        return self._now


def test_pivot_lists_only_index_column():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"r": "str", "k": "str", "v": "int"}},
             {"id": "p", "op": "pivot", "index": "r", "column": "k", "value": "v", "agg": "sum"},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    plan = sensorium.Pipeline({"steps": steps}, Clock()).explain()
    assert [tuple(c) for c in plan[1].columns] == [("r", "str")]
    assert [tuple(c) for c in plan[2].columns] == [("r", "str")]
    assert list(plan[1].inputs) == ["r"]


def test_unpivot_columns():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"r": "str", "x": "decimal", "y": "decimal"}},
             {"id": "u", "op": "unpivot", "keep": ["r"], "columns": ["x", "y"], "name_col": "metric",
              "value_col": "value"}]
    plan = sensorium.Pipeline({"steps": steps}, Clock()).explain()
    assert [tuple(c) for c in plan[1].columns] == [("r", "str"), ("metric", "str"), ("value", "decimal")]
