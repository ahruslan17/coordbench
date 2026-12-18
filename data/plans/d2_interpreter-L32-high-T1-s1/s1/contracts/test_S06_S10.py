"""Boundary tests S06 -> S10 (lists in static types)."""
import knob


def check(src):
    return [(d.code, d.line, d.col) for d in knob.Interpreter().check(src) if d.severity == "error"]


def test_plain_list_annotation_accepts_any_elements():
    assert knob.Interpreter().run('let xs: List = [1, "a"]\nlen(xs)').value == 2


def test_non_list_initializer():
    assert check("let xs: List = 1") == [("TYPE_MISMATCH", 1, 16)]


def test_list_plus_str_is_static_error_at_operator():
    assert check('let a = [1]\nlet b = a + "x"\nb') == [("TYPE_MISMATCH", 2, 11)]


def test_len_is_int():
    assert check("let n: Int = len([1, 2])\nn") == []
