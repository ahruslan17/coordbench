import pytest


def test_threshold_counts_non_reader_rejects(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int"}),
                   {"id": "c", "op": "check", "rules": [{"col": "id", "rule": "range", "min": 0, "max": 5}]},
                   h.writer()], "max_reject_ratio": 0.25}
    ok = sn.Pipeline(d, clock).run({"a.csv": "id\n1\nx\n3\n4\n"})
    assert len(ok.rejects) == 1
    with pytest.raises(sn.PipelineError) as e:
        sn.Pipeline(d, clock).run({"a.csv": "id\n1\nx\n9\n4\n"})
    assert [i.code for i in e.value.issues] == ["TOO_MANY_REJECTS"]
    assert e.value.issues[0].step is None
    assert e.value.result.outputs["out.csv"] == "id\n1\n4\n"


def test_bad_ratio_is_validation_issue(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int"})], "max_reject_ratio": "lots"}
    assert [(i.code, i.step) for i in sn.Pipeline(d, clock).validate()] == [("BAD_STEP", None)]
