"""Boundary tests b_S08_S09: type model <-> generic annotations."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_generic_list_ok():
    assert run("const xs: List[Int] = [1, 2]\nlen(xs)").value == 2
    assert run("const ys: List[List[Int]] = [[1], [2, 3]]\nlen(ys)").value == 2


def test_first_offending_element():
    assert errs(check("const xs: List[Int] = [1, true]")) == [("TYPE_MISMATCH", 1, 27)]


def test_nested_offending_element():
    src = "const ys: List[List[Int]] = [[1], [2, true]]"
    assert errs(check(src)) == [("TYPE_MISMATCH", 1, 39)]


def test_record_generic_field_mismatch():
    src = 'const r: Rec[Int] = {| a: 1, b: "x" |}'
    assert errs(check(src)) == [("TYPE_MISMATCH", 1, 33)]


def test_empty_list_fits_any_generic():
    assert errs(check("const e: List[Str] = []")) == []


def test_runtime_deep_conformity():
    res = run('var v = [1, "a"]\nconst xs: List[Int] = v')
    assert errs(res.diagnostics) == [("TYPE_MISMATCH", 2, 23)]
