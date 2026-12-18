def test_partitioned_jsonl_by_timestamp_date(sn, clock, h):
    d = {"steps": [h.csv_reader({"ts": "timestamp", "a.b": "int"}),
                   {"id": "j", "op": "write_jsonl", "path": "data.jsonl", "partition_by": "ts", "nest": True}]}
    res = sn.Pipeline(d, clock).run({"a.csv": "ts,a.b\n2024-01-02T01:30:00Z,1\n2024-01-01T23:00:00-02:00,2\n,3\n"})
    assert list(res.outputs) == ["ts=2024-01-02/part.jsonl", "ts=__null__/part.jsonl"]
    assert res.outputs["ts=2024-01-02/part.jsonl"] == '{"a":{"b":1}}\n{"a":{"b":2}}\n'
    assert res.outputs["ts=__null__/part.jsonl"] == '{"a":{"b":3}}\n'
