"""Boundary tests S01 (core/reader framework) -> S03 (read_fixed)."""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}
FIELDS = [
    {"name": "id", "start": 0, "width": 3, "type": "int"},
    {"name": "code", "start": 3, "width": 3, "type": "str"},
]


def run(steps, inputs, state=None, **top):
    d = {"steps": steps, "max_reject_ratio": 1.0}
    d.update(top)
    return sensorium.Pipeline(d, Clock(), state).run(inputs)


def rep(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def rej(res):
    return [(r.step, r.source, r.line, r.code) for r in res.rejects]


def codes(steps):
    return [i.code for i in sensorium.Pipeline({"steps": steps}, Clock()).validate()]


def test_registered_as_reader():
    from sensorium.ops import OPS
    assert OPS["read_fixed"].reader is True


def test_bad_value_and_short_line_with_line_numbers():
    r = {"id": "r", "op": "read_fixed", "path": "a.txt", "fields": FIELDS}
    res = run([r, W], {"a.txt": "  1ab \n  xcd \n  3\n"})
    assert res.outputs["out.csv"] == "id,code\n1,ab\n"
    assert rej(res) == [("r", "a.txt", 2, "BAD_VALUE"), ("r", "a.txt", 3, "BAD_ROW")]
    assert rep(res)[0] == ("r", 3, 1, 1, 0, 2)


def test_empty_field_is_null_and_only_spaces_stripped():
    r = {"id": "r", "op": "read_fixed", "path": "a.txt", "fields": FIELDS}
    res = run([r, W], {"a.txt": "   \tb \n"})
    assert res.outputs["out.csv"] == "id,code\n,\tb\n"


def test_downstream_select_sees_field_schema():
    r = {"id": "r", "op": "read_fixed", "path": "a.txt", "fields": FIELDS}
    s = {"id": "s", "op": "select", "columns": ["code"]}
    res = run([r, s, W], {"a.txt": "  1ab \n"})
    assert res.outputs["out.csv"] == "code\nab\n"
    assert codes([r, {"id": "s", "op": "select", "columns": ["nope"]}]) == ["UNKNOWN_COLUMN"]


def test_bad_fields_are_bad_step():
    bad = [{"name": "id", "start": 0, "width": 0, "type": "int"}]
    assert codes([{"id": "r", "op": "read_fixed", "path": "a", "fields": bad}]) == ["BAD_STEP"]
    bad_type = [{"name": "id", "start": 0, "width": 2, "type": "float"}]
    assert codes([{"id": "r", "op": "read_fixed", "path": "a", "fields": bad_type}]) == ["BAD_STEP"]
