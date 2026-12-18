def test_compute_types_feed_filter_and_writer(sn, clock, h):
    cols = {"q": {"op": "/", "args": [{"col": "a"}, {"col": "b"}]},
            "t": {"op": "concat", "args": [{"col": "a"}, {"lit": "-", "type": "str"}, {"col": "q"}]},
            "a": {"op": "*", "args": [{"col": "a"}, {"lit": 2, "type": "int"}]}}
    d = {"steps": [h.csv_reader({"a": "int", "b": "int"}),
                   {"id": "c", "op": "compute", "columns": cols},
                   {"id": "f", "op": "filter", "where": {"col": "q", "op": ">=", "value": "0.00"}},
                   h.writer()]}
    res = sn.Pipeline(d, clock).run({"a.csv": "a,b\n7,2\n1,0\n,3\n"})
    assert res.outputs["out.csv"] == "a,b,q,t\n14,2,3.50,7-3.50\n"
    assert h.report(res)[1] == ("c", 3, 3, 3, 0, 0)


def test_compute_validation_errors(sn, clock, h):
    d = {"steps": [h.csv_reader({"a": "int", "s": "str"}),
                   {"id": "c", "op": "compute", "columns": {
                       "x": {"op": "+", "args": [{"col": "a"}, {"col": "s"}]}}}]}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["BAD_TYPE"]
    d["steps"][1]["columns"] = {"x": {"col": "zz"}}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["UNKNOWN_COLUMN"]
