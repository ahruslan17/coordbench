def _def(h, grace):
    return {"steps": [h.csv_reader({"ts": "timestamp"}, incremental={"column": "ts"}, grace=grace), h.writer()]}


def test_grace_uses_duration_units(sn, clock, h):
    state = {}
    sn.Pipeline(_def(h, "15m"), clock, state).run({"a.csv": "ts\n2024-05-10T16:00:00Z\n"})
    res = sn.Pipeline(_def(h, "15m"), clock, state).run(
        {"a.csv": "ts\n2024-05-10T15:45:00Z\n2024-05-10T15:46:00Z\n"})
    assert res.outputs["out.csv"] == "ts\n2024-05-10T15:46:00Z\n"
    assert h.reconciled(res)


def test_bad_grace_is_bad_step(sn, clock, h):
    assert [i.code for i in sn.Pipeline(_def(h, "soon"), clock).validate()] == ["BAD_STEP"]
