import datetime


def test_bucket_7d_starts_on_thursday_and_offset_input(sn, clock, h):
    d = {"steps": [h.csv_reader({"ts": "timestamp"}),
                   {"id": "b", "op": "bucket", "ts": "ts", "size": "7d"}, h.writer()]}
    res = sn.Pipeline(d, clock).run({"a.csv": "ts\n2024-05-17T13:47:29+02:00\n"})
    assert res.outputs["out.csv"] == "ts,bucket_start\n2024-05-17T11:47:29Z,2024-05-16T00:00:00Z\n"


def test_bucket_bad_size_and_parse_duration(sn, clock, h):
    d = {"steps": [h.csv_reader({"ts": "timestamp"}), {"id": "b", "op": "bucket", "ts": "ts", "size": "2h"}]}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["BAD_STEP"]
    from sensorium.values import parse_duration
    assert parse_duration("15m") == datetime.timedelta(minutes=15)
    assert parse_duration("7d") == datetime.timedelta(days=7)
