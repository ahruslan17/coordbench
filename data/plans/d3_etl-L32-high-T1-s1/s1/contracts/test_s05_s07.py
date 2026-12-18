"""Boundary tests s05_s07: dict typespecs <-> allowed values."""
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


def codes(schema):
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema}]
    return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def test_allowed_exact_null_not_checked():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"s": {"type": "str", "allowed": ["a"]}}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.csv": "s\na\n\nA\n"}, max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == "s\na\n\n"
    assert rejects(res) == [("r", "a.csv", 4, "NOT_ALLOWED")]
    assert "s" in res.rejects[0].detail
    assert report(res)[0] == ("r", 3, 2, 2, 0, 1)


def test_ignore_case_takes_first_matching_spelling():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv",
              "schema": {"s": {"type": "str", "allowed": ["Gold", "GOLD"], "ignore_case": True}}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    res = run(steps, {"a.csv": "s\ngold\nGOLD\n"})
    assert res.outputs["out.csv"] == "s\nGold\nGold\n"


def test_allowed_validation():
    assert codes({"s": {"type": "int", "allowed": ["1"]}}) == ["BAD_STEP"]
    assert codes({"s": {"type": "str", "allowed": ["a"], "ignore_case": "yes"}}) == ["BAD_STEP"]
    assert codes({"s": {"type": "str", "allowed": ["a"]}}) == []
