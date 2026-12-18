def _def(h, **kw):
    return {"steps": [h.csv_reader({"ts": "timestamp", "v": "int"}, incremental={"column": "ts"}, **kw),
                      h.writer()], "max_reject_ratio": 1.0}


def test_incremental_runs_before_keys(sn, clock, h):
    state = {}
    d = _def(h, key=["v"], on_duplicate="first")
    sn.Pipeline(d, clock, state).run({"a.csv": "ts,v\n2024-01-01T05:00:00Z,1\n"})
    res = sn.Pipeline(d, clock, state).run({"a.csv": "ts,v\n2024-01-01T04:00:00Z,2\n2024-01-01T06:00:00Z,2\n"})
    assert res.outputs["out.csv"] == "ts,v\n2024-01-01T06:00:00Z,2\n"
    assert h.report(res)[0] == ("r", 2, 1, 1, 1, 0)


def test_rejected_rows_do_not_move_watermark(sn, clock, h):
    state = {}
    res = sn.Pipeline(_def(h), clock, state).run({"a.csv": "ts,v\n2024-01-01T05:00:00Z,1\n2024-01-09T00:00:00,2\n"})
    assert h.report(res)[0] == ("r", 2, 1, 1, 0, 1)
    res = sn.Pipeline(_def(h), clock, state).run({"a.csv": "ts,v\n2024-01-02T00:00:00Z,3\n"})
    assert res.outputs["out.csv"] == "ts,v\n2024-01-02T00:00:00Z,3\n"


def test_incremental_on_str_column_is_bad_type(sn, clock, h):
    d = {"steps": [h.csv_reader({"s": "str"}, incremental={"column": "s"})]}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["BAD_TYPE"]
