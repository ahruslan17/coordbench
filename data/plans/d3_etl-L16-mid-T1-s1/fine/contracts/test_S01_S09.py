"""Boundary tests S01 -> S09 (scd2)."""
import datetime

import freightflow
from freightflow.registry import OPS

UTC = datetime.timezone.utc


class Clock:
    def __init__(self, now):
        self._now = now

    def now(self):
        return self._now


DIM_SCHEMA = {"id": "int", "plan": "str", "valid_from": "timestamp", "valid_to": "timestamp"}


def steps():
    return [{"id": "s", "op": "read_csv", "path": "src.csv", "schema": {"id": "int", "plan": "str"}},
            {"id": "cur", "op": "read_csv", "path": "dim.csv", "schema": DIM_SCHEMA},
            {"id": "d", "op": "scd2", "input": "s", "current": "cur", "key": ["id"], "tracked": ["plan"]},
            {"id": "w", "op": "write_csv", "path": "out.csv"}]


def test_refs_declared():
    assert OPS["scd2"].refs({"current": "cur"}) == ["cur"]


def test_repeated_keys_untouched_keys_and_sorting():
    now = datetime.datetime(2024, 3, 1, 0, 0, 0, tzinfo=UTC)
    dim = ("id,plan,valid_from,valid_to\n"
           "2,a,2023-01-01T00:00:00Z,\n"
           "1,x,2023-06-01T00:00:00Z,\n")
    res = freightflow.Pipeline({"steps": steps()}, Clock(now)).run(
        {"src.csv": "id,plan\n3,n\n1,y\n1,z\n", "dim.csv": dim})
    assert res.outputs["out.csv"] == (
        "id,plan,valid_from,valid_to\n"
        "1,x,2023-06-01T00:00:00Z,2024-03-01T00:00:00Z\n"
        "1,y,2024-03-01T00:00:00Z,2024-03-01T00:00:00Z\n"
        "1,z,2024-03-01T00:00:00Z,\n"
        "2,a,2023-01-01T00:00:00Z,\n"
        "3,n,2024-03-01T00:00:00Z,\n")
    d = [r for r in res.report if r.step == "d"][0]
    assert (d.rows_in, d.rows_out, d.rows_used, d.filtered, d.rejected) == (3, 5, 3, 0, 0)


def test_clock_is_the_only_time_source():
    now = datetime.datetime(2030, 7, 4, 5, 6, 7, tzinfo=UTC)
    res = freightflow.Pipeline({"steps": steps()}, Clock(now)).run(
        {"src.csv": "id,plan\n1,a\n", "dim.csv": "id,plan,valid_from,valid_to\n"})
    assert res.outputs["out.csv"] == "id,plan,valid_from,valid_to\n1,a,2030-07-04T05:06:07Z,\n"


def test_validation_unknown_current():
    bad = steps()
    bad[2]["current"] = "nope"
    issues = freightflow.Pipeline({"steps": bad}, Clock(datetime.datetime(2024, 1, 1, tzinfo=UTC))).validate()
    assert [(i.code, i.step) for i in issues] == [("UNKNOWN_STEP", "d")]
