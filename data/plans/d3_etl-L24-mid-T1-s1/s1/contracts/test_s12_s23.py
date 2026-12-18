"""Boundary tests s12_s23: pivot / unpivot -> explain()."""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime(2024, 1, 1, tzinfo=timezone.utc)


READ = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"r": "str", "k": "str", "v": "decimal", "w": "decimal"}}


def test_pivot_lists_only_index_column():
    steps = [READ, {"id": "p", "op": "pivot", "index": "r", "column": "k", "value": "v", "agg": "sum"}]
    plan = sensorium.Pipeline({"steps": steps}, Clock()).explain()
    assert list(plan[1].columns) == [("r", "str")]
    assert list(plan[1].inputs) == ["r"]


def test_unpivot_columns():
    steps = [READ, {"id": "u", "op": "unpivot", "keep": ["r"], "columns": ["v", "w"], "name_col": "m", "value_col": "x"}]
    plan = sensorium.Pipeline({"steps": steps}, Clock()).explain()
    assert list(plan[1].columns) == [("r", "str"), ("m", "str"), ("x", "decimal")]
