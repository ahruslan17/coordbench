"""Boundary tests s09_s23: join -> explain()."""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime(2024, 1, 1, tzinfo=timezone.utc)


def test_join_columns_and_implicit_main_input():
    steps = [
        {"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int", "name": "str"}},
        {"id": "rr", "op": "read_csv", "path": "r.csv", "schema": {"rid": "int", "name": "str", "dept": "str"}},
        {"id": "j", "op": "join", "right": "l", "on": [["rid", "id"]], "how": "left"},
    ]
    plan = sensorium.Pipeline({"steps": steps}, Clock()).explain()
    assert list(plan[2].inputs) == ["rr", "l"]
    assert list(plan[2].columns) == [("rid", "int"), ("name", "str"), ("dept", "str"), ("name_r", "str")]
