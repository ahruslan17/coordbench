"""Boundary tests S06 (records) -> S24 (inputs)."""
import tally


def test_dict_input_is_record():
    res = tally.Interpreter().run("print(r)\nr.a + r.b", inputs={"r": {"a": 1, "b": 2}})
    assert res.output == ["{a: 1, b: 2}"]
    assert res.value == 3


def test_dict_input_equality_with_literal():
    res = tally.Interpreter().run("r == {| b: true, a: \"x\" |}", inputs={"r": {"a": "x", "b": True}})
    assert res.value is True


def test_non_str_key_rejected():
    res = tally.Interpreter().run("1", inputs={"r": {1: 2}})
    assert [d.code for d in res.diagnostics] == ["INPUT"]
    d = res.diagnostics[0]
    assert (d.file, d.line, d.col) == ("<inputs>", 1, 1)


def test_none_value_rejected():
    res = tally.Interpreter().run("1", inputs={"r": {"a": None}})
    assert [d.code for d in res.diagnostics] == ["INPUT"]


def test_missing_field_on_input_record():
    res = tally.Interpreter().run("r.zz", inputs={"r": {"a": 1}})
    errs = [d for d in res.diagnostics if d.severity == "error"]
    assert [d.code for d in errs] == ["FIELD"]
    assert (errs[0].line, errs[0].col) == (1, 3)
