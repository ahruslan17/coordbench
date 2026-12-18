def test_options_with_quotes_tabs_and_timestamps(sn, clock, h):
    d = {"steps": [h.csv_reader({"t": "timestamp", "s": "str"}),
                   h.writer(delimiter="\t", null="-", quoting="minimal")]}
    res = sn.Pipeline(d, clock).run({"a.csv": 't,s\n2024-01-01T01:00:00+01:00,"a\tb"\n,"q""q"\n'})
    assert res.outputs["out.csv"] == 't\ts\n2024-01-01T00:00:00Z\t"a\tb"\n-\t"q""q"\n'


def test_defaults_unchanged_and_bad_option(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int", "name": "str"}), h.writer()]}
    res = sn.Pipeline(d, clock).run({"a.csv": 'id,name\n1,"a,b"\n'})
    assert res.outputs["out.csv"] == 'id,name\n1,"a,b"\n'
    d["steps"][1]["quoting"] = "some"
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["BAD_STEP"]
