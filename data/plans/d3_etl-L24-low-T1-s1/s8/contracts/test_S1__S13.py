def test_normalize_then_filter_on_clean_value(sn, clock, h):
    d = {"steps": [h.csv_reader({"s": "str", "n": "int"}),
                   {"id": "n1", "op": "normalize", "columns": {"s": ["collapse_spaces", "trim", "upper"]}},
                   {"id": "f", "op": "filter", "where": {"col": "s", "op": "==", "value": "A B"}},
                   h.writer()]}
    res = sn.Pipeline(d, clock).run({"a.csv": 's,n\n"\ta \r\n b ",1\n,2\nab,3\n'})
    assert res.outputs["out.csv"] == "s,n\nA B,1\n"
    assert h.report(res)[1] == ("n1", 3, 3, 3, 0, 0)


def test_normalize_errors(sn, clock, h):
    d = {"steps": [h.csv_reader({"n": "int"}), {"id": "x", "op": "normalize", "columns": {"n": ["trim"]}}]}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["BAD_TYPE"]
    d = {"steps": [h.csv_reader({"s": "str"}), {"id": "x", "op": "normalize", "columns": {"s": ["title"]}}]}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["BAD_STEP"]
