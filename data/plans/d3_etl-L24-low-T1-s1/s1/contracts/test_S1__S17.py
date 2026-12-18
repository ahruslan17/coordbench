def test_quality_matches_report_per_step(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int"}),
                   {"id": "f", "op": "filter", "where": {"col": "id", "op": ">", "value": 1}},
                   h.writer()], "max_reject_ratio": 1.0}
    res = sn.Pipeline(d, clock).run({"a.csv": "id\n1\nx\n1,2\n5\n"})
    assert res.quality == {"r": {"BAD_VALUE": 1, "BAD_ROW": 1}, "f": {}, "w": {}}
    assert list(res.quality) == ["r", "f", "w"]
    assert res.quality_total == {"BAD_VALUE": 1, "BAD_ROW": 1}
    for rep in res.report:
        assert sum(res.quality[rep.step].values()) == rep.rejected


def test_quality_empty_run(sn, clock):
    res = sn.Pipeline({"steps": []}, clock).run({})
    assert res.quality == {} and res.quality_total == {} and res.outputs == {}
