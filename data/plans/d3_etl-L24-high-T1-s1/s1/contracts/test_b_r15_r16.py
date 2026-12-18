"""Boundary tests R15 (lookup) -> R16 (new-column rule)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def codes(output):
    steps = [{"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int", "code": "str"}},
             {"id": "t", "op": "read_csv", "path": "t.csv", "schema": {"from": "str", "to": "int"}},
             {"id": "k", "op": "lookup", "input": "l", "table": "t", "column": "code", "output": output,
              "default": None}]
    return [(i.code, i.step) for i in ff.Pipeline({"steps": steps}, Clock()).validate()]


def test_output_clash_is_bad_step():
    assert codes("code") == [("BAD_STEP", "k")]
    assert codes("id") == [("BAD_STEP", "k")]


def test_new_output_is_valid():
    assert codes("score") == []
