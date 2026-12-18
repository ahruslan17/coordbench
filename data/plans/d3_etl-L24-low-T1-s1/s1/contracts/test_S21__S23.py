def test_grace_window_and_watermark_does_not_go_back(sn, clock, h):
    d = {"steps": [h.csv_reader({"ts": "timestamp", "v": "int"}, incremental={"column": "ts"}, grace="1h"),
                   h.writer()]}
    state = {}
    sn.Pipeline(d, clock, state).run({"a.csv": "ts,v\n2024-05-10T16:00:00Z,1\n"})
    res = sn.Pipeline(d, clock, state).run({"a.csv": "ts,v\n2024-05-10T15:30:00Z,2\n,3\n"})
    assert res.outputs["out.csv"] == "ts,v\n2024-05-10T15:30:00Z,2\n"
    assert h.report(res)[0] == ("r", 2, 1, 1, 1, 0)
    res = sn.Pipeline(d, clock, state).run({"a.csv": "ts,v\n2024-05-10T15:30:00Z,2\n"})
    assert res.outputs["out.csv"] == "ts,v\n2024-05-10T15:30:00Z,2\n"


def test_grace_without_incremental_is_bad_step(sn, clock, h):
    d = {"steps": [h.csv_reader({"ts": "timestamp"}, grace="1h")]}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["BAD_STEP"]
