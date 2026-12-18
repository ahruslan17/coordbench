def test_explode_then_filter_report(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int", "tags": "str"}),
                   {"id": "e", "op": "explode", "column": "tags", "sep": "|"},
                   {"id": "f", "op": "filter", "where": {"col": "tags", "op": "!=", "value": "y"}},
                   h.writer()]}
    res = sn.Pipeline(d, clock).run({"a.csv": "id,tags\n1,x|y|z\n2,\n"})
    assert res.outputs["out.csv"] == "id,tags\n1,x\n1,z\n"
    assert h.report(res)[1:3] == [("e", 2, 4, 2, 0, 0), ("f", 4, 2, 2, 2, 0)]


def test_split_name_clash_is_bad_step(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int", "tags": "str"}),
                   {"id": "s", "op": "split", "column": "tags", "sep": ",", "into": ["id"]}]}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["BAD_STEP"]
