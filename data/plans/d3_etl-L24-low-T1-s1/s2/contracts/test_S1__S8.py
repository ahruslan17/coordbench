def test_dedupe_last_and_min_positions(sn, clock, h):
    d = {"steps": [h.csv_reader({"k": "str", "v": "int"}),
                   {"id": "d", "op": "dedupe", "key": ["k"], "keep": "last"}, h.writer()]}
    data = {"a.csv": "k,v\na,1\nb,2\na,3\n,4\n"}
    res = sn.Pipeline(d, clock).run(data)
    assert res.outputs["out.csv"] == "k,v\na,3\nb,2\n,4\n"
    assert h.report(res)[1] == ("d", 4, 3, 3, 1, 0)
    d["steps"][1]["keep"] = {"min": "v"}
    res = sn.Pipeline(d, clock).run({"a.csv": "k,v\na,\nb,2\na,3\na,1\n"})
    assert res.outputs["out.csv"] == "k,v\na,1\nb,2\n"
    assert h.reconciled(res)


def test_dedupe_bad_keep(sn, clock, h):
    d = {"steps": [h.csv_reader({"k": "str"}), {"id": "d", "op": "dedupe", "key": ["k"], "keep": "mid"}]}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["BAD_STEP"]
