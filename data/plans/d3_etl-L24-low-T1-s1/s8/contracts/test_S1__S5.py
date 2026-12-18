def test_keys_across_glob_files(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int", "v": "str"}, path="in/*.csv", key=["id"], on_duplicate="first"),
                   h.writer()], "max_reject_ratio": 1.0}
    res = sn.Pipeline(d, clock).run({"in/b.csv": "id,v\n1,b1\n3,b3\n", "in/a.csv": "id,v\n1,a1\n,a2\n"})
    assert res.outputs["out.csv"] == "id,v\n1,a1\n3,b3\n"
    assert h.rejects(res) == [("r", "in/a.csv", 3, "NULL_KEY")]
    assert h.report(res)[0] == ("r", 4, 2, 2, 1, 1)
    assert h.reconciled(res)


def test_glob_without_match_is_missing_input(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int"}, path="in/*.csv", key=["id"])]}
    try:
        sn.Pipeline(d, clock).run({"other.csv": "id\n1\n"})
        assert False
    except sn.PipelineError as e:
        assert [i.code for i in e.issues] == ["MISSING_INPUT"]


def test_unknown_key_column(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int"}, key=["nope"])]}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["UNKNOWN_COLUMN"]
