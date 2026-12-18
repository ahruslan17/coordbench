"""Boundary tests S01 -> S12 (write_jsonl writer)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


R = {"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"i": "int", "d": "decimal", "t": "timestamp", "s": "str"}}


def run(steps, inputs):
    return freightflow.Pipeline({"steps": steps}, Clock()).run(inputs)


def rep(res):
    return [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report]


def test_value_mapping_and_passthrough():
    steps = [R, {"id": "j", "op": "write_jsonl", "path": "out.jsonl"},
             {"id": "w", "op": "write_csv", "path": "out.csv", "columns": ["i"]}]
    res = run(steps, {"a.csv": "i,d,t,s\n1,1.50,2024-05-17T15:47:29+02:00,x\n,,,\n"})
    assert res.outputs["out.jsonl"] == ('{"i":1,"d":"1.50","t":"2024-05-17T13:47:29Z","s":"x"}\n'
                                        '{"i":null,"d":null,"t":null,"s":null}\n')
    assert res.outputs["out.csv"] == "i\n1\n\n"
    assert rep(res)[1] == ("j", 2, 2, 2, 0, 0)


def test_empty_stream_and_columns():
    res = run([R, {"id": "j", "op": "write_jsonl", "path": "out.jsonl", "columns": ["s", "i"]}], {"a.csv": "i,d,t,s\n"})
    assert res.outputs["out.jsonl"] == ""
    res = run([R, {"id": "j", "op": "write_jsonl", "path": "out.jsonl", "columns": ["s", "i"]}],
              {"a.csv": "i,d,t,s\n1,,,x\n"})
    assert res.outputs["out.jsonl"] == '{"s":"x","i":1}\n'


def test_nest():
    res = run([{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"a.b": "int", "a.c": "str", "z": "int"}},
               {"id": "j", "op": "write_jsonl", "path": "out.jsonl", "nest": True}], {"a.csv": "a.b,a.c,z\n1,x,2\n"})
    assert res.outputs["out.jsonl"] == '{"a":{"b":1,"c":"x"},"z":2}\n'


def test_unknown_column():
    p = freightflow.Pipeline({"steps": [R, {"id": "j", "op": "write_jsonl", "path": "o", "columns": ["nope"]}]}, Clock())
    assert [i.code for i in p.validate()] == ["UNKNOWN_COLUMN"]
