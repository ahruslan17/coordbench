def test_ready_ties_run_in_list_order(sn, clock, h):
    d = {"steps": [{"id": "w2", "op": "write_csv", "path": "b.csv", "input": "r2"},
                   h.csv_reader({"id": "int"}, path="b_in.csv", rid="r2"),
                   {"id": "w1", "op": "write_csv", "path": "a.csv", "input": "r1"},
                   h.csv_reader({"id": "int"}, path="a_in.csv", rid="r1")]}
    res = sn.Pipeline(d, clock).run({"a_in.csv": "id\n1\n", "b_in.csv": "id\n2\n"})
    assert [x.step for x in res.report] == ["r2", "w2", "r1", "w1"]
    assert list(res.quality) == ["r2", "w2", "r1", "w1"]


def test_cycle_names_only_cycle_members(sn, clock, h):
    d = {"steps": [{"id": "z", "op": "write_csv", "path": "o.csv", "input": "b"},
                   {"id": "b", "op": "select", "input": "a", "columns": ["id"]},
                   {"id": "a", "op": "filter", "input": "b", "where": {"col": "id", "op": ">", "value": 0}}]}
    issues = sn.Pipeline(d, clock).validate()
    assert [(i.code, i.step) for i in issues] == [("CYCLE", None)]
    msg = issues[0].message
    assert msg.index("b") < msg.rindex("a") and "z" not in msg
