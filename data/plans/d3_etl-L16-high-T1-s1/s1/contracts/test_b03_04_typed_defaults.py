"""Boundary tests S03 -> S04 (defaults are parsed with the column TypeSpec)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


def run(steps, inputs):
    return freightflow.Pipeline({"steps": steps}, Clock()).run(inputs)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def test_date_default_uses_format():
    res = run([{"id": "r", "op": "read_csv", "path": "a.csv",
                "schema": {"d": {"type": "date", "format": "MM/DD/YYYY"}, "id": "int"},
                "defaults": {"d": "03/07/2024"}}, W], {"a.csv": "id\n1\n"})
    assert res.outputs["out.csv"] == "d,id\n2024-03-07,1\n"


def test_decimal_default_uses_decimal_sep():
    res = run([{"id": "r", "op": "read_csv", "path": "a.csv",
                "schema": {"id": "int", "m": {"type": "decimal", "decimal_sep": ","}},
                "defaults": {"m": "1,50"}}, W], {"a.csv": "id\n1\n"})
    assert res.outputs["out.csv"] == "id,m\n1,1.50\n"


def test_default_not_matching_format_is_bad_type():
    p = freightflow.Pipeline({"steps": [{"id": "r", "op": "read_csv", "path": "a.csv",
                                         "schema": {"d": {"type": "date", "format": "MM/DD/YYYY"}},
                                         "defaults": {"d": "2024-99-99"}}]}, Clock())
    assert [i.code for i in p.validate()] == ["BAD_TYPE"]
