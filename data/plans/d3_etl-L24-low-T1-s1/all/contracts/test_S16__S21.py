import pytest


def test_too_many_rejects_leaves_state_unchanged(sn, clock, h):
    d = {"steps": [h.csv_reader({"ts": "timestamp", "v": "int"}, incremental={"column": "ts"}), h.writer()]}
    state = {}
    with pytest.raises(sn.PipelineError) as e:
        sn.Pipeline(d, clock, state).run({"a.csv": "ts,v\n2024-01-01T00:00:00Z,x\n2024-01-02T00:00:00Z,1\n"})
    assert [i.code for i in e.value.issues] == ["TOO_MANY_REJECTS"]
    assert state == {}
    res = sn.Pipeline(d, clock, state).run({"a.csv": "ts,v\n2024-01-01T00:00:00Z,1\n"})
    assert res.outputs["out.csv"] == "ts,v\n2024-01-01T00:00:00Z,1\n"
    assert state != {}


def test_missing_input_leaves_state_unchanged(sn, clock, h):
    d = {"steps": [h.csv_reader({"ts": "timestamp"}, incremental={"column": "ts"})]}
    state = {"keep": 1}
    with pytest.raises(sn.PipelineError):
        sn.Pipeline(d, clock, state).run({})
    assert state == {"keep": 1}
