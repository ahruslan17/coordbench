"""Boundary tests S01 (core) -> S11 (normalize)."""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}
R = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"s": "str", "n": "int"}}


def run(steps, inputs, state=None, **top):
    d = {"steps": steps, "max_reject_ratio": 1.0}
    d.update(top)
    return sensorium.Pipeline(d, Clock(), state).run(inputs)


def rep(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def codes(steps):
    return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def norm(cols):
    return {"id": "n", "op": "normalize", "columns": cols}


def test_tabs_and_order_of_operations_and_nulls():
    res = run([R, norm({"s": ["trim", "collapse_spaces", "upper", "lower"], "n": ["upper"]}), W],
              {"a.csv": "s,n\n\tx\t y ,1\n,2\n"})
    assert res.outputs["out.csv"] == "s,n\nx y,1\n,2\n"
    assert rep(res)[1] == ("n", 2, 2, 2, 0, 0)


def test_validation():
    assert codes([R, norm({"s": ["title"]})]) == ["BAD_STEP"]
    assert codes([R, norm({"zz": ["trim"]})]) == ["UNKNOWN_COLUMN"]
    assert codes([R, norm({"s": ["trim", "nfc"]})]) == []
