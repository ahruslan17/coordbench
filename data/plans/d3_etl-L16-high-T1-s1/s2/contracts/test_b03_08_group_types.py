"""Boundary tests S03 -> S08 (group over date columns)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def run(steps, inputs):
    return freightflow.Pipeline({"steps": steps}, Clock()).run(inputs)


def test_min_max_of_dates():
    r = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"g": "str", "d": "date"}}
    g = {"id": "g", "op": "group", "by": ["g"], "aggs": {"lo": {"fn": "min", "col": "d"}, "hi": {"fn": "max", "col": "d"}}}
    res = run([r, g, W], {"a.csv": "g,d\na,2024-03-07\na,2024-01-02\n"})
    assert res.outputs["out.csv"] == "g,lo,hi\na,2024-01-02,2024-03-07\n"


def test_group_by_formatted_date_orders_chronologically():
    r = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"d": {"type": "date", "format": "DD/MM/YYYY"}}}
    g = {"id": "g", "op": "group", "by": ["d"], "aggs": {"n": {"fn": "count"}}}
    res = run([r, g, W], {"a.csv": "d\n01/02/2024\n02/01/2024\n"})
    assert res.outputs["out.csv"] == "d,n\n2024-01-02,1\n2024-02-01,1\n"
