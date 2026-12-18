FIELDS = [{"name": "id", "start": 0, "width": 3, "type": "int"},
          {"name": "code", "start": 3, "width": 3, "type": "str"}]


def test_fixed_rows_flow_into_core_writer(sn, clock, h):
    d = {"steps": [{"id": "r", "op": "read_fixed", "path": "a.txt", "fields": FIELDS}, h.writer()],
         "max_reject_ratio": 1.0}
    res = sn.Pipeline(d, clock).run({"a.txt": "  1ab \r\n  x cd \n   ef \n  4\n"})
    assert res.outputs["out.csv"] == "id,code\n1,ab\n,ef\n"
    assert h.rejects(res) == [("r", "a.txt", 2, "BAD_VALUE"), ("r", "a.txt", 4, "BAD_ROW")]
    assert h.report(res)[0] == ("r", 4, 2, 2, 0, 2)
    assert h.reconciled(res)


def test_fixed_validation_and_missing_input(sn, clock, h):
    bad = {"steps": [{"id": "r", "op": "read_fixed", "path": "a.txt",
                      "fields": [{"name": "id", "start": 0, "width": 3, "type": "float"}]}]}
    assert [i.code for i in sn.Pipeline(bad, clock).validate()] == ["BAD_STEP"]
    ok = {"steps": [{"id": "r", "op": "read_fixed", "path": "a.txt", "fields": FIELDS}]}
    try:
        sn.Pipeline(ok, clock).run({})
        assert False, "expected PipelineError"
    except sn.PipelineError as e:
        assert [(i.code, i.step) for i in e.issues] == [("MISSING_INPUT", "r")]
