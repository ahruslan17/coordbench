def test_jsonl_after_select_and_passes_stream_on(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int", "d": "decimal", "s": "str"}),
                   {"id": "sel", "op": "select", "columns": ["s", "id", "d"]},
                   {"id": "j", "op": "write_jsonl", "path": "o.jsonl", "columns": ["s", "d"]},
                   h.writer()]}
    res = sn.Pipeline(d, clock).run({"a.csv": 'id,d,s\n1,-0.50,"é ""x"""\n'})
    assert res.outputs["o.jsonl"] == '{"s":"é \\"x\\"","d":"-0.50"}\n'
    assert res.outputs["out.csv"] == 's,id,d\n"é ""x""",1,-0.50\n'
    assert h.report(res)[2] == ("j", 1, 1, 1, 0, 0)


def test_jsonl_unknown_column(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int"}), {"id": "j", "op": "write_jsonl", "path": "o", "columns": ["x"]}]}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["UNKNOWN_COLUMN"]
