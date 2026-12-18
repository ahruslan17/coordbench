"""Boundary tests b_S08_S16: builtin result types <-> static checker."""
import knob


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_str_results():
    assert errs(check('const s: Str = upper("a")')) == []
    assert errs(check('const n: Int = upper("a")')) == [("TYPE_MISMATCH", 1, 16)]
    assert errs(check('const n: Int = join(["a"], "")')) == [("TYPE_MISMATCH", 1, 16)]


def test_split_result_is_list_of_str():
    assert errs(check('const xs: List[Str] = split("a,b", ",")')) == []
    assert errs(check('const xs: List[Int] = split("a,b", ",")')) == [("TYPE_MISMATCH", 1, 23)]


def test_operator_on_inferred_str():
    assert errs(check('const k = upper("x")\nk + 1')) == [("TYPE_MISMATCH", 2, 3)]
