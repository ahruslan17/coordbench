def test_merge_respects_writer_options(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int", "v": "decimal"}),
                   h.writer(mode="merge", key=["id"], delimiter=";", decimal_sep=",", null="NULL")]}
    existing = "id;v\n1;1,50\n2;NULL\n"
    first = sn.Pipeline(d, clock).run({"a.csv": "id,v\n2,2.25\n3,\n", "out.csv": existing})
    assert first.outputs["out.csv"] == "id;v\n1;1,50\n2;2,25\n3;NULL\n"
    second = sn.Pipeline(d, clock).run({"a.csv": "id,v\n2,2.25\n3,\n", "out.csv": first.outputs["out.csv"]})
    assert second.outputs == first.outputs
