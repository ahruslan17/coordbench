"""Boundary tests S02 -> S15 (read_fixed with incremental)."""
import datetime

import freightflow

UTC = datetime.timezone.utc


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)


FIELDS = [{"name": "n", "start": 0, "width": 3, "type": "int"}, {"name": "s", "start": 3, "width": 2, "type": "str"}]


def definition(column="n"):
    return {"steps": [{"id": "fx", "op": "read_fixed", "path": "a.txt", "fields": FIELDS,
                       "incremental": {"column": column}},
                      {"id": "w", "op": "write_csv", "path": "out.csv"}],
            "max_reject_ratio": 1.0}


def test_fixed_incremental_two_runs():
    state = {}
    freightflow.Pipeline(definition(), Clock(), state).run({"a.txt": "  1aa\n  5bb\n"})
    assert state["freightflow.watermark.fx"] == "5"
    res = freightflow.Pipeline(definition(), Clock(), state).run({"a.txt": "  1aa\n  5bb\n  7cc\n   dd\n  x\n"})
    assert res.outputs["out.csv"] == "n,s\n7,cc\n"
    r = res.report[0]
    assert (r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) == (5, 1, 1, 3, 1)
    assert state["freightflow.watermark.fx"] == "7"


def test_fixed_incremental_unknown_field():
    issues = freightflow.Pipeline(definition("zz"), Clock()).validate()
    assert [(i.code, i.step) for i in issues] == [("UNKNOWN_COLUMN", "fx")]
