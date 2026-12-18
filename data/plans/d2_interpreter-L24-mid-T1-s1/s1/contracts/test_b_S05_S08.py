"""Boundary tests b_S05_S08: lists <-> static type inference."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_plain_list_accepts_mixed_elements():
    assert errs(check('const xs: List = [1, "a"]')) == []


def test_list_literal_not_int():
    assert errs(check("const n: Int = [1]")) == [("TYPE_MISMATCH", 1, 16)]


def test_index_of_int_list_is_int():
    assert errs(check('const xs = [1, 2]\nconst y: Str = xs[0]')) == [("TYPE_MISMATCH", 2, 16)]


def test_len_result_is_int():
    assert errs(check("const l: Int = len([1])")) == []


def test_list_plus_int_static():
    assert errs(check("[1] + 1")) == [("TYPE_MISMATCH", 1, 5)]


def test_push_result_is_list():
    assert run("const xs: List = push([1], 2)\nlen(xs)").value == 2
