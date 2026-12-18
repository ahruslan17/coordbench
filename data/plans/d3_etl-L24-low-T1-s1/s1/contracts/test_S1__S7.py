def test_window_desc_with_partitions_keeps_input_order(sn, clock, h):
    d = {"steps": [h.csv_reader({"g": "str", "v": "int"}),
                   {"id": "win", "op": "window", "partition": ["g"], "order": [["v", "desc"]],
                    "fns": {"rk": {"fn": "rank"}, "l": {"fn": "lag", "col": "v"}}},
                   h.writer()]}
    res = sn.Pipeline(d, clock).run({"a.csv": "g,v\na,1\nb,5\na,\na,3\n"})
    assert res.outputs["out.csv"] == "g,v,rk,l\na,1,3,3\nb,5,1,\na,,1,\na,3,2,\n"
    assert h.report(res)[1] == ("win", 4, 4, 4, 0, 0)


def test_window_running_sum_on_str_is_bad_type(sn, clock, h):
    d = {"steps": [h.csv_reader({"g": "str"}),
                   {"id": "win", "op": "window", "partition": [], "order": [["g", "asc"]],
                    "fns": {"s": {"fn": "running_sum", "col": "g"}}}]}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["BAD_TYPE"]
