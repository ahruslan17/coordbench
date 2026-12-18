"""Boundary tests S09 -> S16 (explain of a join step)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


def test_join_inputs_and_columns():
    steps = [{"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int", "name": "str"}},
             {"id": "rr", "op": "read_csv", "path": "r.csv", "schema": {"rid": "int", "name": "str", "dept": "str"}},
             {"id": "j", "op": "join", "input": "l", "right": "rr", "on": [["id", "rid"]], "how": "left"}]
    plan = freightflow.Pipeline({"steps": steps}, Clock()).explain()
    assert list(plan[2].inputs) == ["l", "rr"]
    assert [tuple(c) for c in plan[2].columns] == [("id", "int"), ("name", "str"), ("name_r", "str"), ("dept", "str")]


def test_join_default_input_is_previous_step():
    steps = [{"id": "rr", "op": "read_csv", "path": "r.csv", "schema": {"rid": "int"}},
             {"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int"}},
             {"id": "j", "op": "join", "right": "rr", "on": [["id", "rid"]], "how": "inner"}]
    plan = freightflow.Pipeline({"steps": steps}, Clock()).explain()
    assert list(plan[2].inputs) == ["l", "rr"]
    assert [tuple(c) for c in plan[2].columns] == [("id", "int")]
