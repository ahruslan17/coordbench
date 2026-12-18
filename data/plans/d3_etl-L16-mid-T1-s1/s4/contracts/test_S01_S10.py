"""Boundary tests S01 -> S10 (normalize)."""
import datetime

import freightflow

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


def pipeline(steps):
    return freightflow.Pipeline({"steps": steps, "max_reject_ratio": 1.0}, Clock())


def norm(ops, text):
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"s": "str", "n": "int"}},
             {"id": "z", "op": "normalize", "columns": {"s": ops, "n": ["trim"]}},
             {"id": "w", "op": "write_csv", "path": "out.csv"}]
    return pipeline(steps).run({"a.csv": "s,n\n" + text})


def test_trim_handles_tabs_and_quoted_newlines():
    res = norm(["trim", "collapse_spaces"], '"\t a \n\n b\r\n",1\n,2\n')
    assert res.outputs["out.csv"] == "s,n\na b,1\n,2\n"
    z = [r for r in res.report if r.step == "z"][0]
    assert (z.rows_in, z.rows_out, z.rows_used, z.filtered, z.rejected) == (2, 2, 2, 0, 0)


def test_collapse_does_not_trim_and_order_matters():
    # spaces need no quoting, so the collapsed value is written as is
    assert norm(["collapse_spaces"], '"  a  b  ",1\n').outputs["out.csv"] == "s,n\n a b ,1\n"
    assert norm(["upper", "lower"], "AbC,1\n").outputs["out.csv"] == "s,n\nabc,1\n"


def test_validation():
    base = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"s": "str"}}]
    issues = pipeline(base + [{"id": "z", "op": "normalize", "columns": {"s": ["title"]}}]).validate()
    assert [(i.code, i.step) for i in issues] == [("BAD_STEP", "z")]
    issues = pipeline(base + [{"id": "z", "op": "normalize", "columns": {"q": ["trim"]}}]).validate()
    assert [(i.code, i.step) for i in issues] == [("UNKNOWN_COLUMN", "z")]
