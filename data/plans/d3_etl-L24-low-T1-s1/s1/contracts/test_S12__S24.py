import datetime


def test_current_listed_after_scd2(sn, clock, h):
    clock.set(datetime.datetime(2024, 3, 1, tzinfo=datetime.timezone.utc))
    d = {"steps": [h.csv_reader({"id": "int", "plan": "str"}, path="src.csv", rid="s"),
                   {"id": "d", "op": "scd2", "current": "cur", "key": ["id"], "tracked": ["plan"]},
                   h.writer(),
                   h.csv_reader({"id": "int", "plan": "str", "valid_from": "timestamp", "valid_to": "timestamp"},
                                path="dim.csv", rid="cur")]}
    res = sn.Pipeline(d, clock).run({"src.csv": "id,plan\n1,basic\n",
                                     "dim.csv": "id,plan,valid_from,valid_to\n1,basic,2024-01-01T00:00:00Z,\n"})
    assert [x.step for x in res.report] == ["s", "cur", "d", "w"]
    assert res.outputs["out.csv"] == "id,plan,valid_from,valid_to\n1,basic,2024-01-01T00:00:00Z,\n"


def test_cycle_through_current(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int", "plan": "str"}, path="src.csv", rid="s"),
                   {"id": "d", "op": "scd2", "input": "s", "current": "d", "key": ["id"], "tracked": ["plan"]}]}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["CYCLE"]
