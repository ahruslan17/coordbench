"""Boundary tests R24 (engine core) -> R09 (window)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def run(fns, text, order=(("v", "asc"),)):
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"g": "str", "v": "int"}},
             {"id": "w", "op": "window", "partition": ["g"], "order": [list(o) for o in order], "fns": fns},
             {"id": "o", "op": "write_csv", "path": "o.csv"}]
    return ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": text})


def test_null_partition_rows_are_separate_partitions():
    res = run({"rn": {"fn": "row_number"}}, "g,v\n,1\na,5\n,2\na,3\n")
    assert res.outputs["o.csv"] == "g,v,rn\n,1,1\na,5,2\n,2,1\na,3,1\n"


def test_desc_puts_nulls_first_and_rank_input_order():
    res = run({"rn": {"fn": "row_number"}, "rk": {"fn": "rank"}}, "g,v\na,1\na,\na,3\na,3\n",
              order=(("v", "desc"),))
    assert res.outputs["o.csv"] == "g,v,rn,rk\na,1,4,4\na,,1,1\na,3,2,2\na,3,3,2\n"


def test_running_sum_type_checked():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"g": "str", "s": "str"}},
             {"id": "w", "op": "window", "partition": ["g"], "order": [["s", "asc"]],
              "fns": {"x": {"fn": "running_sum", "col": "s"}}}]
    assert [i.code for i in ff.Pipeline({"steps": steps}, Clock()).validate()] == ["BAD_TYPE"]
