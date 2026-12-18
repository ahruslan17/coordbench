def test_default_fills_missing_column_and_is_typed(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int", "n": "int"}, defaults={"n": "7"}),
                   {"id": "f", "op": "filter", "where": {"col": "n", "op": ">", "value": 5}},
                   h.writer()]}
    res = sn.Pipeline(d, clock).run({"a.csv": "id\n1\n2\n"})
    assert res.outputs["out.csv"] == "id,n\n1,7\n2,7\n"
    assert res.rejects == []


def test_missing_column_without_default_is_null(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int", "n": "str"}), h.writer()]}
    res = sn.Pipeline(d, clock).run({"a.csv": "id\n1\n"})
    assert res.outputs["out.csv"] == "id,n\n1,\n"


def test_extra_column_default_is_error(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int"}), h.writer()], "max_reject_ratio": 1.0}
    res = sn.Pipeline(d, clock).run({"a.csv": "id,x\n1,a\n"})
    assert h.rejects(res) == [("r", "a.csv", 2, "EXTRA_COLUMN")]
    assert h.report(res)[0] == ("r", 1, 0, 0, 0, 1)


def test_bad_default_is_bad_type(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int"}, defaults={"id": "x"})]}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["BAD_TYPE"]


def test_read_jsonl_flattens_and_rejects_extra(sn, clock, h):
    d = {"steps": [{"id": "j", "op": "read_jsonl", "path": "a.jsonl",
                    "schema": {"id": "int", "a.b": "str"}}, h.writer()], "max_reject_ratio": 1.0}
    res = sn.Pipeline(d, clock).run({"a.jsonl": '{"id": 1, "a": {"b": "x"}}\n{"id": 2, "z": 1}\n'})
    assert res.outputs["out.csv"] == "id,a.b\n1,x\n"
    assert h.rejects(res) == [("j", "a.jsonl", 2, "EXTRA_COLUMN")]
