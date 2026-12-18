"""Boundary tests S03 (read_fixed) -> S05 (type formats)."""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import sensorium  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def run(steps, inputs, state=None, **top):
    d = {"steps": steps, "max_reject_ratio": 1.0}
    d.update(top)
    return sensorium.Pipeline(d, Clock(), state).run(inputs)


def test_fixed_field_with_dict_types():
    fields = [
        {"name": "d", "start": 0, "width": 8, "type": {"type": "date", "format": "YYYYMMDD"}},
        {"name": "x", "start": 8, "width": 5, "type": {"type": "decimal", "decimal_sep": ","}},
    ]
    r = {"id": "r", "op": "read_fixed", "path": "a.txt", "fields": fields}
    res = run([r, W], {"a.txt": "20240307 1,50\n        2,000\n"})
    assert res.outputs["out.csv"] == 'd,x\n2024-03-07,1.50\n,2.000\n'


def test_fixed_bad_dict_type_is_bad_step():
    fields = [{"name": "d", "start": 0, "width": 8, "type": {"type": "str", "format": "YYYYMMDD"}}]
    issues = sensorium.Pipeline({"steps": [{"id": "r", "op": "read_fixed", "path": "a", "fields": fields}]}, Clock()).validate()
    assert [i.code for i in issues] == ["BAD_STEP"]
