"""Boundary tests b_S06_S07: record field access <-> nil / ?. / ??."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_coalesce_basics_and_precedence():
    assert run("nil ?? 5").value == 5
    assert run("1 ?? 5").value == 1
    assert run("nil ?? nil ?? 3").value == 3
    assert run("nil ?? 1 + 2").value == 3


def test_coalesce_right_is_lazy():
    res = run("const z = 0\n1 ?? 10 / z")
    assert res.value == 1
    assert errs(res.diagnostics) == []


def test_optional_field_on_nil_and_record():
    assert run("const r = nil\nr?.a").value is None
    assert run("const r = {| a: 1 |}\nr?.a").value == 1


def test_optional_field_missing_is_field_error():
    assert errs(run("const r = {| a: 1 |}\nr?.b").diagnostics) == [("FIELD", 2, 4)]


def test_nil_access_positions():
    assert errs(run("const r = nil\nr.a").diagnostics) == [("NIL_ACCESS", 2, 2)]
    assert errs(run("const r = nil\nr[0]").diagnostics) == [("NIL_ACCESS", 2, 2)]
    assert errs(run("const r = nil\nr()").diagnostics) == [("NIL_ACCESS", 2, 2)]


def test_nil_printing_nested():
    assert run("print(nil, [nil], {| a: nil |})").output == ["nil [nil] {a: nil}"]


def test_no_value_is_not_nil():
    res = run("if false { 1 } ?? 2")
    assert errs(res.diagnostics) == [("NO_VALUE", 1, 1)]


def test_nil_equality():
    assert run("nil == nil").value is True
