import datetime


def _def(h):
    return {"steps": [h.csv_reader({"id": "int", "plan": "str"}, path="src.csv", rid="s"),
                      h.csv_reader({"id": "int", "plan": "str", "valid_from": "timestamp", "valid_to": "timestamp"},
                                   path="dim.csv", rid="cur"),
                      {"id": "d", "op": "scd2", "input": "s", "current": "cur", "key": ["id"], "tracked": ["plan"]},
                      h.writer()], "max_reject_ratio": 1.0}


def test_scd2_same_key_twice_and_null_key(sn, clock, h):
    clock.set(datetime.datetime(2024, 3, 1, tzinfo=datetime.timezone.utc))
    data = {"src.csv": "id,plan\n2,a\n2,b\n,x\n",
            "dim.csv": "id,plan,valid_from,valid_to\n1,basic,2024-01-01T00:00:00Z,\n"}
    res = sn.Pipeline(_def(h), clock).run(data)
    assert res.outputs["out.csv"] == ("id,plan,valid_from,valid_to\n1,basic,2024-01-01T00:00:00Z,\n"
                                      "2,a,2024-03-01T00:00:00Z,2024-03-01T00:00:00Z\n2,b,2024-03-01T00:00:00Z,\n")
    assert h.rejects(res) == [("d", "src.csv", 4, "NULL_KEY")]
    assert h.report(res)[2] == ("d", 3, 3, 2, 0, 1)


def test_scd2_current_without_valid_to(sn, clock, h):
    d = _def(h)
    d["steps"][1]["schema"] = {"id": "int", "plan": "str", "valid_from": "timestamp"}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["UNKNOWN_COLUMN"]
