"""Boundary tests s01_s21: writers -> merge mode and idempotency."""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    def now(self):
        return self._now


def run(steps, inputs, clock=None, state=None):
    return sensorium.Pipeline({"steps": steps}, clock or Clock(), state).run(inputs)


def rep(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def validate(steps):
    return [(i.code, i.step) for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def pipeline(**w):
    return [
        {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "name": "str"}},
        {"id": "w", "op": "write_csv", "path": "out.csv", **w},
    ]


def test_duplicate_new_keys_replace_in_place():
    inputs = {"a.csv": "id,name\n3,c\n2,X\n3,d\n", "out.csv": "id,name\n1,a\n2,b\n"}
    res = run(pipeline(mode="merge", key=["id"]), inputs)
    assert res.outputs["out.csv"] == "id,name\n1,a\n2,X\n3,d\n"
    assert rep(res)[1] == ("w", 3, 3, 3, 0, 0)
    again = run(pipeline(mode="merge", key=["id"]), {**inputs, "out.csv": res.outputs["out.csv"]})
    assert again.outputs == res.outputs


def test_existing_header_matched_by_name_and_scratch_write():
    res = run(pipeline(mode="merge", key=["id"]), {"a.csv": "id,name\n2,b\n", "out.csv": "name,id\na,1\n"})
    assert res.outputs["out.csv"] == "id,name\n1,a\n2,b\n"
    res = run(pipeline(mode="merge", key=["id"]), {"a.csv": "id,name\n2,b\n"})
    assert res.outputs["out.csv"] == "id,name\n2,b\n"


def test_overwrite_is_default_and_deterministic():
    inputs = {"a.csv": "id,name\n2,b\n", "out.csv": "id,name\n1,a\n"}
    first = run(pipeline(), inputs)
    second = run(pipeline(), inputs)
    assert first.outputs == second.outputs == {"out.csv": "id,name\n2,b\n"}


def test_merge_validation():
    assert validate(pipeline(mode="merge")) == [("BAD_STEP", "w")]
    assert validate(pipeline(mode="upsert", key=["id"])) == [("BAD_STEP", "w")]
    assert validate(pipeline(mode="merge", key=["zz"])) == [("UNKNOWN_COLUMN", "w")]
