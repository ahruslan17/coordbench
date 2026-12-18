"""Boundary tests S03 -> S05 (allowed/ignore_case options in TypeSpec)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402
from freightflow import values  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


def test_type_spec_keeps_options():
    spec = values.type_spec({"type": "str", "allowed": ["Gold"], "ignore_case": True})
    assert spec.name == "str"
    assert spec.options["allowed"] == ["Gold"]
    assert spec.options["ignore_case"] is True


def test_ignore_case_first_spelling():
    res = freightflow.Pipeline({"steps": [
        {"id": "r", "op": "read_csv", "path": "a.csv",
         "schema": {"s": {"type": "str", "allowed": ["Gold", "GOLD"], "ignore_case": True}}},
        {"id": "w", "op": "write_csv", "path": "out.csv"}]}, Clock()).run({"a.csv": "s\ngold\n"})
    assert res.outputs["out.csv"] == "s\nGold\n"


def test_allowed_on_int_is_bad_step():
    p = freightflow.Pipeline({"steps": [{"id": "r", "op": "read_csv", "path": "a.csv",
                                         "schema": {"n": {"type": "int", "allowed": ["1"]}}}]}, Clock())
    assert [i.code for i in p.validate()] == ["BAD_STEP"]
