import copy


def test_runs_are_idempotent_and_inputs_untouched(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int", "name": "str"}), h.writer(mode="merge", key=["id"])]}
    inputs = {"a.csv": "id,name\n3,c\n1,A\n3,C\n", "out.csv": "id,name\n1,a\n2,b\n"}
    before_inputs, before_def = copy.deepcopy(inputs), copy.deepcopy(d)
    first = sn.Pipeline(d, clock).run(inputs)
    second = sn.Pipeline(d, clock).run(inputs)
    assert inputs == before_inputs and d == before_def
    assert first.outputs == second.outputs
    assert first.outputs["out.csv"] == "id,name\n1,A\n2,b\n3,C\n"
    assert h.report(first)[1] == ("w", 3, 3, 3, 0, 0)


def test_merge_without_existing_output_writes_from_scratch(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int"}), h.writer(mode="merge", key=["id"])]}
    assert sn.Pipeline(d, clock).run({"a.csv": "id\n1\n"}).outputs["out.csv"] == "id\n1\n"
    d["steps"][1].pop("key")
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["BAD_STEP"]
