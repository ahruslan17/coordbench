def test_check_unique_regex_and_warnings(sn, clock, h):
    rules = [{"col": "code", "rule": "regex", "pattern": "[A-Z]{2}", "level": "warn"},
             {"col": "id", "rule": "unique"}]
    d = {"steps": [h.csv_reader({"id": "int", "code": "str"}), {"id": "c", "op": "check", "rules": rules},
                   h.writer()], "max_reject_ratio": 1.0}
    res = sn.Pipeline(d, clock).run({"a.csv": "id,code\n1,AB\n1,ABC\n,\n,x\n"})
    assert res.outputs["out.csv"] == "id,code\n1,AB\n,\n,x\n"
    assert h.rejects(res) == [("c", "a.csv", 3, "CHECK_UNIQUE")]
    assert [(w.step, w.source, w.line, w.rule) for w in res.warnings] == [
        ("c", "a.csv", 3, "regex"), ("c", "a.csv", 5, "regex")]
    assert h.report(res)[1] == ("c", 4, 3, 3, 0, 1)


def test_check_unknown_rule(sn, clock, h):
    d = {"steps": [h.csv_reader({"id": "int"}), {"id": "c", "op": "check",
                                                  "rules": [{"col": "id", "rule": "positive"}]}]}
    assert [i.code for i in sn.Pipeline(d, clock).validate()] == ["BAD_STEP"]
