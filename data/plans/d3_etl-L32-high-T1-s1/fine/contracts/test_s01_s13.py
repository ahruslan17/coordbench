"""Boundary tests s01_s13: core <-> dedupe."""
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


def pipeline(keep, schema=None):
    return [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema or {"k": "str", "v": "int", "i": "int"}},
            {"id": "d", "op": "dedupe", "key": ["k"], "keep": keep},
            {"id": "w", "op": "write_csv", "path": "out.csv"}]


def test_keep_last_at_first_position():
    res = run(pipeline("last"), {"a.csv": "k,v,i\na,1,1\nb,2,2\na,3,3\n"})
    assert res.outputs["out.csv"] == "k,v,i\na,3,3\nb,2,2\n"
    assert report(res)[1] == ("d", 3, 2, 2, 1, 0)


def test_min_ignores_null_and_ties_keep_earliest():
    res = run(pipeline({"min": "v"}), {"a.csv": "k,v,i\na,,1\na,5,2\na,2,3\na,2,4\n"})
    assert res.outputs["out.csv"] == "k,v,i\na,2,3\n"


def test_all_null_group_keeps_first_and_null_keys_never_duplicate():
    res = run(pipeline({"max": "v"}), {"a.csv": "k,v,i\na,,1\n,1,2\na,,3\n,1,4\n"})
    assert res.outputs["out.csv"] == "k,v,i\na,,1\n,1,2\n,1,4\n"
    assert report(res)[1] == ("d", 4, 3, 3, 1, 0)


def test_dedupe_validation():
    def codes(keep):
        return [i.code for i in sensorium.Pipeline({"steps": pipeline(keep)}, Clock()).validate()]
    assert codes("middle") == ["BAD_STEP"]
    assert codes({"max": "zz"}) == ["UNKNOWN_COLUMN"]
