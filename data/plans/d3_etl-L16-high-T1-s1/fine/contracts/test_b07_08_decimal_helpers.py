"""Boundary tests S07 -> S08 (shared decimal helpers used by group)."""
import datetime
import pathlib
import sys
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402
from freightflow import values  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


def test_helpers():
    assert values.scale_of(Decimal("1.50")) == 2
    assert values.scale_of(7) == 0
    assert str(values.round_half_even(Decimal("2.00005"), 4)) == "2.0000"
    assert str(values.round_half_even(Decimal("2.00015"), 4)) == "2.0002"
    assert str(values.round_half_even(Decimal("2"), 4)) == "2.0000"


def test_group_sum_scale_and_avg_rounding():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"g": "str", "d": "decimal", "i": "int"}},
             {"id": "g", "op": "group", "by": ["g"],
              "aggs": {"s": {"fn": "sum", "col": "d"}, "a": {"fn": "avg", "col": "i"}}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = freightflow.Pipeline({"steps": steps}, Clock()).run({"a.csv": "g,d,i\na,1.5,1\na,2.25,2\na,,2\n"})
    assert res.outputs["out.csv"] == "g,s,a\na,3.75,1.6667\n"
