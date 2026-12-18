"""Boundary tests s01_s18: core <-> normalize."""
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


def pipeline(columns, schema=None):
    return [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema or {"s": "str"}},
            {"id": "n", "op": "normalize", "columns": columns},
            {"id": "w", "op": "write_csv", "path": "out.csv"}]


def test_trim_and_collapse_handle_tabs_and_newlines():
    res = run(pipeline({"s": ["trim", "collapse_spaces", "upper"]}), {"a.csv": 's\n"\t a\t\tB\n"\n\n'})
    assert res.outputs["out.csv"] == "s\nA B\n\n"
    assert report(res)[1] == ("n", 2, 2, 2, 0, 0)


def test_normalize_validation():
    def codes(steps):
        return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]
    assert codes(pipeline({"s": ["trim"]}, schema={"s": "int"})) == ["BAD_TYPE"]
    assert codes(pipeline({"s": ["titlecase"]})) == ["BAD_STEP"]
    assert codes(pipeline({"zz": ["trim"]})) == ["UNKNOWN_COLUMN"]
