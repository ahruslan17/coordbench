def test_partitioned_csv_keeps_options_and_null_last(sn, clock, h):
    d = {"steps": [h.csv_reader({"k": "int", "v": "decimal"}),
                   h.writer(path="o/x.csv", partition_by="k", delimiter=";", decimal_sep=",", null="N")]}
    res = sn.Pipeline(d, clock).run({"a.csv": "k,v\n10,1.5\n,2.0\n9,\n10,3.25\n"})
    assert list(res.outputs) == ["o/k=9/part.csv", "o/k=10/part.csv", "o/k=__null__/part.csv"]
    assert res.outputs["o/k=10/part.csv"] == "v\n1,5\n3,25\n"
    assert res.outputs["o/k=9/part.csv"] == "v\nN\n"
    assert res.outputs["o/k=__null__/part.csv"] == "v\n2,0\n"


def test_unknown_partition_column(sn, clock, h):
    d = {"steps": [h.csv_reader({"k": "int"}), h.writer(partition_by="zz")]}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["UNKNOWN_COLUMN"]
