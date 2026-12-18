"""Boundary tests R24 (engine core) -> R14 (scd2)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def __init__(self, now):
        self._now = now

    def now(self):
        return self._now


DIM = "id,plan,valid_from,valid_to\n2,old,2023-01-01T00:00:00Z,2024-01-01T00:00:00Z\n2,basic,2024-01-01T00:00:00Z,\n"


def run(src, now):
    steps = [{"id": "s", "op": "read_csv", "path": "src.csv", "schema": {"id": "int", "plan": "str"}},
             {"id": "cur", "op": "read_csv", "path": "dim.csv",
              "schema": {"id": "int", "plan": "str", "valid_from": "timestamp", "valid_to": "timestamp"}},
             {"id": "d", "op": "scd2", "input": "s", "current": "cur", "key": ["id"], "tracked": ["plan"]},
             {"id": "w", "op": "write_csv", "path": "o.csv"}]
    return ff.Pipeline({"steps": steps}, Clock(now)).run({"src.csv": src, "dim.csv": DIM})


def test_clock_in_other_zone_is_utc_and_same_key_applied_in_order():
    now = _dt.datetime(2024, 3, 1, 1, 0, 0, tzinfo=_dt.timezone(_dt.timedelta(hours=1)))
    res = run("id,plan\n2,pro\n2,max\n1,free\n,x\n", now)
    assert res.outputs["o.csv"] == (
        "id,plan,valid_from,valid_to\n"
        "1,free,2024-03-01T00:00:00Z,\n"
        "2,old,2023-01-01T00:00:00Z,2024-01-01T00:00:00Z\n"
        "2,basic,2024-01-01T00:00:00Z,2024-03-01T00:00:00Z\n"
        "2,pro,2024-03-01T00:00:00Z,2024-03-01T00:00:00Z\n"
        "2,max,2024-03-01T00:00:00Z,\n")
    assert [(x.line, x.code) for x in res.rejects] == [(5, "NULL_KEY")]
    d = [x for x in res.report if x.step == "d"][0]
    assert (d.rows_in, d.rows_out, d.rows_used) == (4, 5, 3)
