def test_read_fixed_accepts_and_ignores_schema_evolution_options(sn, clock, h):
    d = {"steps": [{"id": "r", "op": "read_fixed", "path": "a.txt",
                    "fields": [{"name": "id", "start": 0, "width": 2, "type": "int"},
                               {"name": "s", "start": 2, "width": 2, "type": "str"}],
                    "defaults": {"s": "zz"}, "on_extra": "error"}, h.writer()]}
    p = sn.Pipeline(d, clock)
    assert p.validate() == []
    res = p.run({"a.txt": " 1  \n 2ab\n"})
    assert res.outputs["out.csv"] == "id,s\n1,\n2,ab\n"
    assert res.rejects == []
