"""Boundary tests s01_s03: core reader pipeline <-> read_fixed."""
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


FIELDS = [{"name": "id", "start": 0, "width": 3, "type": "int"},
          {"name": "code", "start": 3, "width": 3, "type": "str"}]


def test_fixed_bad_value_is_rejected_and_counted():
    steps = [{"id": "r", "op": "read_fixed", "path": "a.txt", "fields": FIELDS},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.txt": "  1ab \n  xcd \n"}, max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == "id,code\n1,ab\n"
    assert rejects(res) == [("r", "a.txt", 2, "BAD_VALUE")]
    assert "id" in res.rejects[0].detail
    assert report(res)[0] == ("r", 2, 1, 1, 0, 1)


def test_fixed_only_space_is_stripped_and_empty_is_null():
    steps = [{"id": "r", "op": "read_fixed", "path": "a.txt", "fields": FIELDS},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.txt": "  1\tb \n   cd \n"})
    assert res.outputs["out.csv"] == "id,code\n1,\tb\n,cd\n"


def test_fixed_rows_feed_a_filter():
    steps = [{"id": "r", "op": "read_fixed", "path": "a.txt", "fields": FIELDS},
             {"id": "f", "op": "filter", "where": {"col": "id", "op": ">=", "value": 2}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.txt": "  1ab \r\n  2cd \r\n"})
    assert res.outputs["out.csv"] == "id,code\n2,cd\n"
    assert report(res) == [("r", 2, 2, 2, 0, 0), ("f", 2, 1, 1, 1, 0), ("w", 1, 1, 1, 0, 0)]


def test_fixed_bad_fields_definition_is_bad_step():
    definition = {"steps": [{"id": "r", "op": "read_fixed", "path": "a.txt",
                             "fields": [{"name": "id", "start": -1, "width": 3, "type": "int"}]}]}
    assert [i.code for i in sensorium.Pipeline(definition, Clock()).validate()] == ["BAD_STEP"]
