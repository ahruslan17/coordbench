def test_merge_jsonl(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int", "name": "str"}),
                   {"id": "j", "op": "write_jsonl", "path": "o.jsonl", "mode": "merge", "key": ["id"]}]}
    existing = '{"id":1,"name":"a"}\n{"id":2,"name":"b"}\n'
    first = sn.Pipeline(d, clock).run({"a.csv": "id,name\n2,B\n4,\n", "o.jsonl": existing})
    assert first.outputs["o.jsonl"] == '{"id":1,"name":"a"}\n{"id":2,"name":"B"}\n{"id":4,"name":null}\n'
    second = sn.Pipeline(d, clock).run({"a.csv": "id,name\n2,B\n4,\n", "o.jsonl": first.outputs["o.jsonl"]})
    assert second.outputs == first.outputs
    assert [x.rows_out for x in second.report] == [2, 2]
