"""Boundary tests S01 -> S05 (NOT_ALLOWED from parse_row)."""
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


def rep(res):
    return [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report]


W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def test_not_allowed_reject_and_report():
    res = run([{"id": "r", "op": "read_csv", "path": "a.csv",
                "schema": {"s": {"type": "str", "allowed": ["a", "b"]}}}, W], {"a.csv": "s\na\nc\n"})
    assert res.outputs["out.csv"] == "s\na\n"
    assert [(x.step, x.source, x.line, x.code) for x in res.rejects] == [("r", "a.csv", 3, "NOT_ALLOWED")]
    assert "s" in res.rejects[0].detail
    assert rep(res)[0] == ("r", 2, 1, 1, 0, 1)


def test_null_is_always_allowed():
    res = run([{"id": "r", "op": "read_csv", "path": "a.csv",
                "schema": {"id": "int", "s": {"type": "str", "allowed": ["a"]}}}, W], {"a.csv": "id,s\n1,a\n2,\n"})
    assert res.outputs["out.csv"] == "id,s\n1,a\n2,\n"


def test_case_sensitive_by_default():
    res = run([{"id": "r", "op": "read_csv", "path": "a.csv",
                "schema": {"s": {"type": "str", "allowed": ["Gold"]}}}, W], {"a.csv": "s\nGOLD\n"})
    assert [x.code for x in res.rejects] == ["NOT_ALLOWED"]
