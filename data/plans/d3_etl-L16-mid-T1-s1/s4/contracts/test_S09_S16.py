"""Boundary tests S09 -> S16 (scd2 with a forward current reference)."""
import datetime

import freightflow

UTC = datetime.timezone.utc


class Clock:
    def __init__(self):
        self.calls = 0

    def now(self):
        self.calls += 1
        return datetime.datetime(2024, 3, 1, 0, 0, 0, tzinfo=UTC) + datetime.timedelta(seconds=self.calls - 1)


DIM = {"id": "int", "plan": "str", "valid_from": "timestamp", "valid_to": "timestamp"}


def test_scd2_current_listed_later_single_clock_reading():
    steps = [{"id": "d", "op": "scd2", "input": "s", "current": "cur", "key": ["id"], "tracked": ["plan"]},
             {"id": "w", "op": "write_csv", "path": "out.csv", "input": "d"},
             {"id": "s", "op": "read_csv", "path": "src.csv", "schema": {"id": "int", "plan": "str"}},
             {"id": "cur", "op": "read_csv", "path": "dim.csv", "schema": DIM}]
    res = freightflow.Pipeline({"steps": steps}, Clock()).run(
        {"src.csv": "id,plan\n1,pro\n2,free\n",
         "dim.csv": "id,plan,valid_from,valid_to\n1,basic,2024-01-01T00:00:00Z,\n"})
    assert [r.step for r in res.report] == ["s", "cur", "d", "w"]
    assert res.outputs["out.csv"] == (
        "id,plan,valid_from,valid_to\n"
        "1,basic,2024-01-01T00:00:00Z,2024-03-01T00:00:00Z\n"
        "1,pro,2024-03-01T00:00:00Z,\n"
        "2,free,2024-03-01T00:00:00Z,\n")


def test_scd2_current_cycle():
    steps = [{"id": "s", "op": "read_csv", "path": "src.csv", "schema": {"id": "int", "plan": "str"}},
             {"id": "d", "op": "scd2", "input": "s", "current": "d", "key": ["id"], "tracked": ["plan"]}]
    issues = freightflow.Pipeline({"steps": steps}, Clock()).validate()
    assert [(i.code, i.step) for i in issues] == [("CYCLE", None)]
    assert issues[0].message == "d"
