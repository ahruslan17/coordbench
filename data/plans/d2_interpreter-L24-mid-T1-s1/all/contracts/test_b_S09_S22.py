"""Boundary tests b_S09_S22: annotations/collections <-> formatter."""
import knob


def fmt(src):
    return knob.Interpreter().format_source(src)


def same_behaviour(src, files=None):
    interp = knob.Interpreter(files=files)
    a = interp.run(src)
    b = interp.run(interp.format_source(src))
    assert (a.value, a.output, [d.code for d in a.diagnostics]) == (
        b.value, b.output, [d.code for d in b.diagnostics])


def test_generic_annotation_and_list():
    assert fmt("const xs:List[Int]=[1,2]") == "const xs: List[Int] = [1, 2]\n"


def test_map_annotation_and_record():
    assert fmt("var m:Map[Str,Int]={|a:1,b:2|}") == "var m: Map[Str, Int] = {| a: 1, b: 2 |}\n"


def test_empty_record_and_plain_rec():
    assert fmt("const e:Rec={| |}") == "const e: Rec = {| |}\n"


def test_parentheses_kept():
    assert fmt("(1+2)*3") == "(1 + 2) * 3\n"


def test_index_slice_field():
    src = "const xs=[1,2,3]\nconst r={|a:xs|}\nr.a[0]+len(r?.a[1:])"
    out = fmt(src)
    assert out == "const xs = [1, 2, 3]\nconst r = {| a: xs |}\nr.a[0] + len(r?.a[1:])\n"
    assert fmt(out) == out
    same_behaviour(src)
