"""Boundary tests s04_s08: multi-file readers <-> primary keys."""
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


def reader(path, **extra):
    return {"id": "r", "op": "read_csv", "path": path, "schema": {"id": "int", "name": "str"}, "key": ["id"], **extra}


W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def test_duplicates_detected_across_glob_files():
    res = run([reader("p/*.csv"), W], {"p/a.csv": "id,name\n1,a\n", "p/b.csv": "name,id\nb,1\nc,2\n"},
              max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == "id,name\n1,a\n2,c\n"
    assert rejects(res) == [("r", "p/b.csv", 2, "DUPLICATE_KEY")]
    assert report(res)[0] == ("r", 3, 2, 2, 0, 1)


def test_last_keeps_position_of_last_occurrence():
    res = run([reader("a.csv", on_duplicate="last"), W], {"a.csv": "id,name\n1,a\n2,b\n1,c\n"})
    assert res.outputs["out.csv"] == "id,name\n2,b\n1,c\n"
    assert report(res)[0] == ("r", 3, 2, 2, 1, 0)


def test_null_key_checked_first_and_excluded_from_duplicates():
    res = run([reader("a.csv", on_duplicate="first"), W], {"a.csv": "id,name\n1,a\n,x\n1,b\n,y\n"},
              max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == "id,name\n1,a\n"
    assert rejects(res) == [("r", "a.csv", 3, "NULL_KEY"), ("r", "a.csv", 5, "NULL_KEY")]
    assert report(res)[0] == ("r", 4, 1, 1, 1, 2)


def test_key_validation():
    def codes(step):
        return [i.code for i in sensorium.Pipeline({"steps": [step]}, Clock()).validate()]
    assert codes({**reader("a.csv"), "key": ["zz"]}) == ["UNKNOWN_COLUMN"]
    assert codes(reader("a.csv", on_duplicate="newest")) == ["BAD_STEP"]
