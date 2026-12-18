def _unpivot(h, name_col, value_col):
    return {"steps": [h.csv_reader({"r": "str", "x": "int", "y": "int"}),
                      {"id": "u", "op": "unpivot", "keep": ["r"], "columns": ["x", "y"],
                       "name_col": name_col, "value_col": value_col}, h.writer()]}


def test_unpivot_new_column_clash_is_bad_step(sn, clock, h):
    assert [i.code for i in sn.Pipeline(_unpivot(h, "r", "v"), clock).validate()] == ["BAD_STEP"]
    assert [i.code for i in sn.Pipeline(_unpivot(h, "m", "x"), clock).validate()] == ["BAD_STEP"]


def test_unpivot_still_works(sn, clock, h):
    res = sn.Pipeline(_unpivot(h, "m", "v"), clock).run({"a.csv": "r,x,y\na,1,\n"})
    assert res.outputs["out.csv"] == "r,m,v\na,x,1\na,y,\n"
    assert h.report(res)[1] == ("u", 1, 2, 1, 0, 0)
