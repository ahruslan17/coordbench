"""Boundary tests b_S01_S06: core parser/values <-> records."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_field_read():
    assert run("const rec = {| a: 1, b: 2 |}\nrec.b").value == 2


def test_with_replaces_in_place_and_appends():
    res = run('with({| a: 1, b: 2 |}, "a", 9)')
    assert res.value == {"a": 9, "b": 2}
    assert list(res.value.keys()) == ["a", "b"]
    res = run('with({| b: 1 |}, "a", 2)')
    assert list(res.value.keys()) == ["b", "a"]


def test_missing_field_at_field_name():
    assert errs(run("const r = {| a: 1 |}\nr.b").diagnostics) == [("FIELD", 2, 3)]


def test_duplicate_field_is_static_redeclared():
    res = run('print("x")\n{| a: 1, a: 2 |}')
    assert errs(res.diagnostics) == [("REDECLARED", 2, 10)]
    assert res.output == []


def test_equality_ignores_order():
    assert run("{| a: 1, b: 2 |} == {| b: 2, a: 1 |}").value is True
    assert run("{| a: 1 |} == {| a: 1, b: 2 |}").value is False


def test_printed_forms():
    assert run('print({| a: 1, b: "x" |}, {| |})').output == ['{a: 1, b: "x"} {}']


def test_field_access_on_int_at_dot():
    assert errs(run("const n = 1\nn.a").diagnostics) == [("TYPE_MISMATCH", 2, 2)]


def test_empty_record_python_value():
    assert run("{| |}").value == {}
