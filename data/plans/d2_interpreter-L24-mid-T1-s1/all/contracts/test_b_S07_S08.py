"""Boundary tests b_S07_S08: nil / records <-> static types."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_nil_not_assignable_to_int():
    assert errs(check("const x: Int = nil")) == [("TYPE_MISMATCH", 1, 16)]


def test_nil_annotation():
    assert errs(check("const n: Nil = nil")) == []


def test_coalesce_with_nil_left_takes_right_type():
    assert errs(check("const x: Int = nil ?? 1")) == []


def test_rec_annotation_and_optional_access():
    assert run("const r: Rec = {| a: 1 |}\nr?.a").value == 1


def test_nil_arithmetic_static():
    assert errs(check("nil + 1")) == [("TYPE_MISMATCH", 1, 5)]


def test_record_is_not_list():
    assert errs(check("const xs: List = {| a: 1 |}")) == [("TYPE_MISMATCH", 1, 18)]
