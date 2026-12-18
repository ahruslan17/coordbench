"""Boundary tests S12 -> S15 (merge mode of write_jsonl)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


STEPS = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "name": "str"}},
         {"id": "j", "op": "write_jsonl", "path": "out.jsonl", "mode": "merge", "key": ["id"]}]


def test_jsonl_merge_and_idempotence():
    inputs = {"a.csv": "id,name\n2,B\n3,c\n", "out.jsonl": '{"id":1,"name":"a"}\n{"id":2,"name":"b"}\n'}
    first = freightflow.Pipeline({"steps": STEPS}, Clock()).run(inputs)
    assert first.outputs["out.jsonl"] == '{"id":1,"name":"a"}\n{"id":2,"name":"B"}\n{"id":3,"name":"c"}\n'
    assert [x.rows_out for x in first.report] == [2, 2]
    second = freightflow.Pipeline({"steps": STEPS}, Clock()).run({**inputs, "out.jsonl": first.outputs["out.jsonl"]})
    assert second.outputs == first.outputs


def test_jsonl_merge_from_scratch():
    res = freightflow.Pipeline({"steps": STEPS}, Clock()).run({"a.csv": "id,name\n1,a\n"})
    assert res.outputs["out.jsonl"] == '{"id":1,"name":"a"}\n'
