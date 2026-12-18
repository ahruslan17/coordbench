"""Boundary tests s01_s13: core engine -> scd2."""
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


def rej(res):
    return [(r.step, r.source, r.line, r.code) for r in res.rejects]


def validate(steps):
    return [(i.code, i.step) for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


DIM_SCHEMA = {"id": "int", "plan": "str", "valid_from": "timestamp", "valid_to": "timestamp"}


def pipeline(dim_schema=DIM_SCHEMA, current="cur"):
    return [
        {"id": "s", "op": "read_csv", "path": "src.csv", "schema": {"id": "int", "plan": "str"}},
        {"id": "cur", "op": "read_csv", "path": "dim.csv", "schema": dim_schema},
        {"id": "d", "op": "scd2", "input": "s", "current": current, "key": ["id"], "tracked": ["plan"]},
        {"id": "w", "op": "write_csv", "path": "out.csv"},
    ]


def test_same_key_twice_null_key_and_history_kept():
    clock = Clock(datetime(2024, 3, 1, tzinfo=timezone.utc))
    dim = ("id,plan,valid_from,valid_to\n1,a,2023-01-01T00:00:00Z,2023-06-01T00:00:00Z\n"
           "1,b,2023-06-01T00:00:00Z,\n")
    res = run(pipeline(), {"src.csv": "id,plan\n1,c\n,z\n1,d\n2,e\n", "dim.csv": dim}, clock)
    assert res.outputs["out.csv"] == (
        "id,plan,valid_from,valid_to\n"
        "1,a,2023-01-01T00:00:00Z,2023-06-01T00:00:00Z\n"
        "1,b,2023-06-01T00:00:00Z,2024-03-01T00:00:00Z\n"
        "1,c,2024-03-01T00:00:00Z,2024-03-01T00:00:00Z\n"
        "1,d,2024-03-01T00:00:00Z,\n"
        "2,e,2024-03-01T00:00:00Z,\n")
    assert rej(res) == [("d", "src.csv", 3, "NULL_KEY")]
    assert rep(res)[2] == ("d", 4, 5, 3, 0, 1)


def test_scd2_validation():
    assert validate(pipeline(current="nope")) == [("UNKNOWN_STEP", "d")]
    assert validate(pipeline(dim_schema={"id": "int", "plan": "str", "valid_from": "timestamp"})) == [("UNKNOWN_COLUMN", "d")]
    bad = {**DIM_SCHEMA, "valid_to": "str"}
    assert validate(pipeline(dim_schema=bad)) == [("BAD_TYPE", "d")]
