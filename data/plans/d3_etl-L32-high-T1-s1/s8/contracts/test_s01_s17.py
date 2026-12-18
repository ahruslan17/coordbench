"""Boundary tests s01_s17: core clock/references <-> scd2."""
import datetime

import sensorium

UTC = datetime.timezone.utc


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)

    def now(self):
        return self._now


def run(steps, inputs, clock=None, state=None, **top):
    return sensorium.Pipeline({"steps": steps, **top}, clock or Clock(), state).run(inputs)


def report(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def rejects(res):
    return [(r.step, r.source, r.line, r.code) for r in res.rejects]


STEPS = [{"id": "s", "op": "read_csv", "path": "src.csv", "schema": {"id": "int", "plan": "str"}},
         {"id": "cur", "op": "read_csv", "path": "dim.csv",
          "schema": {"id": "int", "plan": "str", "valid_from": "timestamp", "valid_to": "timestamp"}},
         {"id": "d", "op": "scd2", "input": "s", "current": "cur", "key": ["id"], "tracked": ["plan"]},
         {"id": "w", "op": "write_csv", "path": "out.csv"}]


def test_repeated_key_in_one_run_and_null_key():
    clock = Clock(datetime.datetime(2024, 3, 1, 0, 0, 0, tzinfo=UTC))
    res = run(STEPS, {"src.csv": "id,plan\n2,a\n1,b\n1,c\n,z\n",
                      "dim.csv": "id,plan,valid_from,valid_to\n1,a,2024-01-01T00:00:00Z,\n"},
              clock=clock, max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == ("id,plan,valid_from,valid_to\n"
                                      "1,a,2024-01-01T00:00:00Z,2024-03-01T00:00:00Z\n"
                                      "1,b,2024-03-01T00:00:00Z,2024-03-01T00:00:00Z\n"
                                      "1,c,2024-03-01T00:00:00Z,\n"
                                      "2,a,2024-03-01T00:00:00Z,\n")
    assert rejects(res) == [("d", "src.csv", 5, "NULL_KEY")]
    assert report(res)[2] == ("d", 4, 4, 3, 0, 1)


def test_scd2_validation():
    bad = [dict(s) for s in STEPS]
    bad[2] = {**bad[2], "tracked": ["nope"]}
    found = [i.code for i in sensorium.Pipeline({"steps": bad}, Clock()).validate()]
    assert found and set(found) == {"UNKNOWN_COLUMN"}
