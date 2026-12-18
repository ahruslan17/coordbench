def test_allowed_flows_into_filter_with_canonical_spelling(sn, clock, h):
    schema = {"s": {"type": "str", "allowed": ["Gold", "Silver"], "ignore_case": True}}
    d = {"steps": [h.csv_reader(schema),
                   {"id": "f", "op": "filter", "where": {"col": "s", "op": "==", "value": "Gold"}},
                   h.writer()], "max_reject_ratio": 1.0}
    res = sn.Pipeline(d, clock).run({"a.csv": "s\ngold\nbronze\n\nSILVER\n"})
    assert res.outputs["out.csv"] == "s\nGold\n"
    assert h.rejects(res) == [("r", "a.csv", 3, "NOT_ALLOWED")]
    assert h.report(res)[:2] == [("r", 4, 3, 3, 0, 1), ("f", 3, 1, 1, 2, 0)]


def test_malformed_allowed_entry_is_bad_step(sn, clock, h):
    d = {"steps": [h.csv_reader({"s": {"type": "str", "allowed": "a"}})]}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["BAD_STEP"]
