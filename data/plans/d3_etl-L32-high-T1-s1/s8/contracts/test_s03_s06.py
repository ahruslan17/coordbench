"""Boundary tests s03_s06: read_fixed <-> schema evolution options."""
import datetime

import sensorium

UTC = datetime.timezone.utc


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)

    def now(self):
        return self._now


def report(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def test_read_fixed_accepts_and_ignores_defaults_and_on_extra():
    definition = {"steps": [
        {"id": "r", "op": "read_fixed", "path": "a.txt",
         "fields": [{"name": "id", "start": 0, "width": 2, "type": "int"}],
         "defaults": {"id": "5"}, "on_extra": "error"},
        {"id": "w", "op": "write_csv", "path": "out.csv"}]}
    p = sensorium.Pipeline(definition, Clock())
    assert p.validate() == []
    res = p.run({"a.txt": " 1\n  \n"})
    assert res.outputs["out.csv"] == "id\n1\n\n"
    assert report(res)[0] == ("r", 2, 2, 2, 0, 0)
