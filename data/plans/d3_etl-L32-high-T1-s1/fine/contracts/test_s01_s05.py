"""Boundary tests s01_s05: core typed values <-> type formats."""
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


def test_formatted_timestamp_is_new_york_local_time():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv",
              "schema": {"t": {"type": "timestamp", "format": "YYYY/MM/DD HH:MM:SS"}}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.csv": "t\n2024/07/01 08:00:00\n2024/11/03 01:30:00\n2024/03/10 02:30:00\n"},
              max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == "t\n2024-07-01T12:00:00Z\n2024-11-03T05:30:00Z\n"
    assert rejects(res) == [("r", "a.csv", 4, "BAD_VALUE")]


def test_plain_date_type_and_filter_literal():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"d": "date"}},
             {"id": "f", "op": "filter", "where": {"col": "d", "op": ">=", "value": "2024-03-01"}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.csv": "d\n2024-02-29\n2023-02-29\n2024-03-01\n"}, max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == "d\n2024-03-01\n"
    assert rejects(res) == [("r", "a.csv", 3, "BAD_VALUE")]
    assert report(res)[:2] == [("r", 3, 2, 2, 0, 1), ("f", 2, 1, 1, 1, 0)]


def test_date_format_with_literal_separators():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"d": {"type": "date", "format": "DD.MM.YYYY"}}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.csv": "d\n07.03.2024\n"})
    assert res.outputs["out.csv"] == "d\n2024-03-07\n"


def test_decimal_sep_only_accepts_given_separator():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"x": {"type": "decimal", "decimal_sep": ","}}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.csv": 'x\n"1,5"\n1.50\n'}, max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == "x\n1.5\n"
    assert rejects(res) == [("r", "a.csv", 3, "BAD_VALUE")]


def test_option_on_wrong_type_is_bad_step():
    definition = {"steps": [{"id": "r", "op": "read_csv", "path": "a.csv",
                             "schema": {"x": {"type": "int", "format": "YYYY"}}}]}
    assert [i.code for i in sensorium.Pipeline(definition, Clock()).validate()] == ["BAD_STEP"]
