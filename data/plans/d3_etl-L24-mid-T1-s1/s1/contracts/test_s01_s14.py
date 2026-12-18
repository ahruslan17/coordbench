"""Boundary tests s01_s14: core engine -> normalize."""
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


def rep(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def validate(steps):
    return [(i.code, i.step) for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def pipeline(columns):
    return [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "s": "str"}},
        {"id": "n", "op": "normalize", "columns": columns},
        {"id": "w", "op": "write_csv", "path": "out.csv"},
    ]


def test_order_of_operations_and_nulls():
    res = run(pipeline({"s": ["collapse_spaces", "trim", "upper"]}),
              {"a.csv": 'id,s\n1,"\t  Hello\t\tWorld  "\n2,\n'})
    assert res.outputs["out.csv"] == "id,s\n1,HELLO WORLD\n2,\n"
    assert rep(res)[1] == ("n", 2, 2, 2, 0, 0)


def test_unicode_lower():
    res = run(pipeline({"s": ["lower"]}), {"a.csv": "id,s\n1,ÄÖ\n"})
    assert res.outputs["out.csv"] == "id,s\n1,äö\n"


def test_normalize_validation():
    assert validate(pipeline({"id": ["trim"]})) == [("BAD_TYPE", "n")]
    assert validate(pipeline({"s": ["title"]})) == [("BAD_STEP", "n")]
    assert validate(pipeline({"zz": ["trim"]})) == [("UNKNOWN_COLUMN", "n")]
