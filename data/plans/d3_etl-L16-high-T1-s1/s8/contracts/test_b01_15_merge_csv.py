"""Boundary tests S01 -> S15 (merge mode of write_csv)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


R = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "name": "str"}}
W = {"id": "w", "op": "write_csv", "path": "out.csv", "mode": "merge", "key": ["id"]}


def run(steps, inputs):
    return freightflow.Pipeline({"steps": steps}, Clock()).run(inputs)


def rep(res):
    return [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report]


def test_merge_in_place_and_idempotent():
    inputs = {"a.csv": "id,name\n2,B\n4,d\n", "out.csv": "id,name\n1,a\n2,b\n3,c\n"}
    first = run([R, W], inputs)
    assert first.outputs["out.csv"] == "id,name\n1,a\n2,B\n3,c\n4,d\n"
    assert rep(first) == [("r", 2, 2, 2, 0, 0), ("w", 2, 2, 2, 0, 0)]
    second = run([R, W], {**inputs, "out.csv": first.outputs["out.csv"]})
    assert second.outputs == first.outputs


def test_merge_without_existing_output_writes_from_scratch():
    res = run([R, W], {"a.csv": "id,name\n2,\"x,y\"\n"})
    assert res.outputs["out.csv"] == 'id,name\n2,"x,y"\n'


def test_merge_without_key_is_bad_step():
    p = freightflow.Pipeline({"steps": [R, {"id": "w", "op": "write_csv", "path": "out.csv", "mode": "merge"}]}, Clock())
    assert [i.code for i in p.validate()] == ["BAD_STEP"]


def test_same_run_twice_identical():
    inputs = {"a.csv": "id,name\n1,a\n"}
    assert run([R, {"id": "w", "op": "write_csv", "path": "out.csv"}], inputs).outputs == \
        run([R, {"id": "w", "op": "write_csv", "path": "out.csv"}], inputs).outputs
