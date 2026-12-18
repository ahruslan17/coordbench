"""Boundary tests S08 -> S10 (nil in static types)."""
import knob


def check(src):
    return [(d.code, d.line, d.col) for d in knob.Interpreter().check(src) if d.severity == "error"]


def test_nil_annotation():
    assert knob.Interpreter().run("let n: Nil = nil\nn ?? 1").value == 1


def test_nil_is_not_int():
    assert check("let n: Int = nil") == [("TYPE_MISMATCH", 1, 14)]


def test_rec_annotation():
    assert check("let r: Rec = {| a: 1 |}\nr.a") == []


def test_nil_access_is_runtime_only():
    assert check("let r = nil\nr.a") == []
    res = knob.Interpreter().run("let r = nil\nr.a")
    assert [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"] == [("NIL_ACCESS", 2, 2)]
