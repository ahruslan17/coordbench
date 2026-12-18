"""Boundary tests S07 -> S08 (nil, ??, ?.)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def errors(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_optional_field_on_nil_and_record():
    res = run("let r = nil\nr?.a")
    assert errors(res) == []
    assert res.value is None
    assert run("let r = {| a: 1 |}\nr?.a").value == 1


def test_nil_access_positions():
    assert errors(run("let r = nil\nr.a")) == [("NIL_ACCESS", 2, 2)]
    assert errors(run("let xs = nil\nxs[0]")) == [("NIL_ACCESS", 2, 3)]
    assert errors(run("let f = nil\nf(1)")) == [("NIL_ACCESS", 2, 2)]


def test_coalesce_precedence_and_associativity():
    assert run("nil ?? 1 + 2").value == 3
    assert run("1 ?? 2 ?? 3").value == 1
    assert run("let r = {| a: nil |}\nr.a ?? 7").value == 7


def test_coalesce_is_lazy():
    res = run("1 ?? print(5)")
    assert res.output == []
    assert res.value == 1


def test_printed_form():
    assert run("print(nil, [nil], {| a: nil |})").output == ["nil [nil] {a: nil}"]
