"""Boundary tests S01 (core) -> S08 (window)."""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "out", "op": "write_csv", "path": "out.csv"}
R = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"g": "str", "v": "int"}}
DATA = {"a.csv": "g,v\na,3\nb,1\na,1\na,\n"}


def run(steps, inputs, state=None, **top):
    d = {"steps": steps, "max_reject_ratio": 1.0}
    d.update(top)
    return sensorium.Pipeline(d, Clock(), state).run(inputs)


def rep(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def codes(steps):
    return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def test_desc_puts_nulls_first_and_partitions_are_separate():
    w = {"id": "w", "op": "window", "partition": ["g"], "order": [["v", "desc"]], "fns": {"rn": {"fn": "row_number"}}}
    res = run([R, w, W], DATA)
    assert res.outputs["out.csv"] == "g,v,rn\na,3,2\nb,1,1\na,1,3\na,,1\n"
    assert rep(res)[1] == ("w", 4, 4, 4, 0, 0)


def test_lag_default_offset_asc_nulls_last():
    w = {"id": "w", "op": "window", "partition": ["g"], "order": [["v", "asc"]], "fns": {"l": {"fn": "lag", "col": "v"}}}
    res = run([R, w, W], DATA)
    assert res.outputs["out.csv"] == "g,v,l\na,3,1\nb,1,\na,1,\na,,3\n"


def test_running_sum_decimal_keeps_scale_and_new_column_visible_downstream():
    r = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"v": "decimal"}}
    w = {"id": "w", "op": "window", "partition": [], "order": [["v", "asc"]], "fns": {"s": {"fn": "running_sum", "col": "v"}}}
    s = {"id": "s", "op": "select", "columns": ["s"]}
    res = run([r, w, s, W], {"a.csv": "v\n2.25\n1.5\n"})
    assert res.outputs["out.csv"] == "s\n3.75\n1.5\n"


def test_window_validation():
    ok = {"id": "w", "op": "window", "partition": ["g"], "order": [["v", "asc"]], "fns": {"s": {"fn": "running_sum", "col": "g"}}}
    assert codes([R, ok]) == ["BAD_TYPE"]
    bad_fn = dict(ok, fns={"s": {"fn": "median", "col": "v"}})
    assert codes([R, bad_fn]) == ["BAD_STEP"]
    bad_col = dict(ok, partition=["zz"], fns={"rn": {"fn": "row_number"}})
    assert codes([R, bad_col]) == ["UNKNOWN_COLUMN"]
