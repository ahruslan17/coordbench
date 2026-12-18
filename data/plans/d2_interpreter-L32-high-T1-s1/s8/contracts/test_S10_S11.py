"""Boundary tests S10 -> S11 (generic collection types)."""
import knob


def check(src):
    return [(d.code, d.line, d.col) for d in knob.Interpreter().check(src) if d.severity == "error"]


def test_generic_list_ok():
    assert knob.Interpreter().run("let xs: List[Int] = [1, 2]\nlen(xs)").value == 2


def test_first_offending_element():
    assert check('let xs: List[Str] = ["a", 1]') == [("TYPE_MISMATCH", 1, 27)]


def test_rec_of_int():
    assert check('let r: Rec[Int] = {| a: 1, b: "x" |}') == [("TYPE_MISMATCH", 1, 31)]


def test_nested_innermost_offending_element():
    assert check('let ys: List[List[Int]] = [[1], ["a"]]') == [("TYPE_MISMATCH", 1, 34)]


def test_empty_literal_fits():
    assert check("let e: List[Int] = []\ne") == []


def test_runtime_element_check():
    res = knob.Interpreter().run('let a = [1, "x"]\nlet b: List[Int] = a\nb')
    assert [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"] == [("TYPE_MISMATCH", 2, 20)]
