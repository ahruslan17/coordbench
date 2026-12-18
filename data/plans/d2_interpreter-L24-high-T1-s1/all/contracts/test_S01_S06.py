"""Boundary tests S01 (core) -> S06 (records)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_printed_form():
    res = run('print({| a: 1, b: "x" |})')
    assert res.output == ['{a: 1, b: "x"}']


def test_python_value_keeps_field_order():
    res = run("{| b: 1, a: 2 |}")
    assert res.value == {"b": 1, "a": 2}
    assert list(res.value.keys()) == ["b", "a"]


def test_duplicate_field_is_redeclared_at_second_name():
    diags = tally.Interpreter().check("{| a: 1, a: 2 |}")
    errs = errors(diags)
    assert [d.code for d in errs] == ["REDECLARED"]
    assert (errs[0].line, errs[0].col) == (1, 10)


def test_missing_field_is_field_error_at_name():
    res = run("{| a: 1 |}.b")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["FIELD"]
    assert (errs[0].line, errs[0].col) == (1, 12)


def test_equality_ignores_order():
    assert run("{| a: 1, b: 2 |} == {| b: 2, a: 1 |}").value is True
    assert run("{| a: 1 |} == {| a: 1, b: 2 |}").value is False


def test_with_appends_new_field_and_keeps_original():
    res = run("let r = {| a: 1 |}\nlet s = with(r, \"b\", 2)\nprint(r, s)\nwith(s, \"a\", 5)")
    assert res.output == ["{a: 1} {a: 1, b: 2}"]
    assert list(res.value.items()) == [("a", 5), ("b", 2)]


def test_empty_record():
    res = run("print({| |})\n{| |}")
    assert res.output == ["{}"]
    assert res.value == {}
