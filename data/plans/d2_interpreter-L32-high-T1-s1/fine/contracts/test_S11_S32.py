"""Boundary tests S11 -> S32 (annotations and collection literals)."""
import knob


def fmt(src):
    out = knob.Interpreter().format_source(src)
    assert knob.Interpreter().format_source(out) == out
    return out


def test_generic_annotation_and_list():
    assert fmt("let xs:List[Int]=[1,2]") == "let xs: List[Int] = [1, 2]\n"


def test_record_literal():
    assert fmt('var r:Rec[Str]={|a:"x"|}') == 'var r: Rec[Str] = {| a: "x" |}\n'
    assert fmt("let e={||}") == "let e = {| |}\n"
