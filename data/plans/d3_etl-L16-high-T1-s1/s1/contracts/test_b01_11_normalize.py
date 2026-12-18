"""Boundary tests S01 -> S11 (normalize op)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


W = {"id": "w", "op": "write_csv", "path": "out.csv"}


def run(steps, inputs):
    return freightflow.Pipeline({"steps": steps}, Clock()).run(inputs)


def rep(res):
    return [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report]


def test_ops_in_list_order_and_report():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "s": "str"}},
             {"id": "n", "op": "normalize", "columns": {"s": ["trim", "lower", "collapse_spaces"]}}, W]
    res = run(steps, {"a.csv": "id,s\n1,  A \t  b \n2,\n"})
    assert res.outputs["out.csv"] == "id,s\n1,a b\n2,\n"
    assert rep(res)[1] == ("n", 2, 2, 2, 0, 0)


def test_nfc_upper():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"s": "str"}},
             {"id": "n", "op": "normalize", "columns": {"s": ["nfc", "upper"]}}, W]
    res = run(steps, {"a.csv": "s\ná\n"})
    assert res.outputs["out.csv"] == "s\nÁ\n"


def test_non_str_column_is_bad_type():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int"}},
             {"id": "n", "op": "normalize", "columns": {"id": ["trim"]}}]
    assert [i.code for i in freightflow.Pipeline({"steps": steps}, Clock()).validate()] == ["BAD_TYPE"]
