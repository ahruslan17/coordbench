"""Boundary tests R03 (glob inputs) -> R06 (primary keys across files)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


INPUTS = {"p/b.csv": "id,n\n1,b1\n3,b3\n", "p/a.csv": "n,id\na1,1\na2,2\n"}


def run(policy):
    steps = [{"id": "r", "op": "read_csv", "path": "p/*.csv", "schema": {"id": "int", "n": "str"},
              "key": ["id"], "on_duplicate": policy},
             {"id": "w", "op": "write_csv", "path": "o.csv"}]
    return ff.Pipeline({"steps": steps}, Clock()).run(dict(INPUTS))


def test_last_across_files_in_path_order():
    res = run("last")
    assert res.outputs["o.csv"] == "id,n\n2,a2\n1,b1\n3,b3\n"
    assert res.report[0].filtered == 1


def test_reject_reports_actual_file():
    res = run("reject")
    assert res.outputs["o.csv"] == "id,n\n1,a1\n2,a2\n3,b3\n"
    assert [(x.source, x.line, x.code) for x in res.rejects] == [("p/b.csv", 2, "DUPLICATE_KEY")]
