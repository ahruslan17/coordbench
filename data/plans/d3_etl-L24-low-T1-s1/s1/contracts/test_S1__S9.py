def test_pivot_count_with_null_index_and_int_columns(sn, clock, h):
    d = {"steps": [h.csv_reader({"r": "str", "k": "int", "v": "int"}),
                   {"id": "p", "op": "pivot", "index": "r", "column": "k", "value": "v", "agg": "count"},
                   h.writer()]}
    res = sn.Pipeline(d, clock).run({"a.csv": "r,k,v\nb,10,1\n,2,5\na,2,\nb,2,4\n"})
    assert res.outputs["out.csv"] == "r,2,10\na,0,0\nb,1,1\n,1,0\n"
    assert h.report(res)[1] == ("p", 4, 3, 4, 0, 0)
    assert h.reconciled(res)


def test_unpivot_mixed_types_is_bad_type(sn, clock, h):
    d = {"steps": [h.csv_reader({"r": "str", "x": "int", "y": "str"}),
                   {"id": "u", "op": "unpivot", "keep": ["r"], "columns": ["x", "y"],
                    "name_col": "m", "value_col": "val"}]}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["BAD_TYPE"]
