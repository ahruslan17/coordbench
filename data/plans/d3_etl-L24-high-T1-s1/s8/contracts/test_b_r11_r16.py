"""Boundary tests R11 (unpivot) -> R16 (new-column rule)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def codes(name_col, value_col):
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"r": "str", "x": "int", "y": "int"}},
             {"id": "u", "op": "unpivot", "keep": ["r"], "columns": ["x", "y"], "name_col": name_col,
              "value_col": value_col}]
    return [(i.code, i.step) for i in ff.Pipeline({"steps": steps}, Clock()).validate()]


def test_existing_names_are_bad_step():
    assert codes("r", "value") == [("BAD_STEP", "u")]
    assert codes("metric", "x") == [("BAD_STEP", "u")]
    assert codes("same", "same") == [("BAD_STEP", "u")]


def test_fresh_names_are_valid():
    assert codes("metric", "value") == []
