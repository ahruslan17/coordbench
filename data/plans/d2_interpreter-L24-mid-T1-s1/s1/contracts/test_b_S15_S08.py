"""Boundary tests b_S15_S08: var/const symbols <-> annotations and checks."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_annotated_var_assignment_checked_statically():
    assert errs(check('var x: Int = 1\nx = "a"')) == [("TYPE_MISMATCH", 2, 5)]


def test_unannotated_var_is_not_checked():
    assert errs(check('var x = 1\nx = "a"')) == []


def test_annotated_var_ok():
    assert run("var x: Int = 1\nx = 5\nx").value == 5


def test_var_annotation_bool_mismatch():
    assert errs(check("var b: Bool = 1")) == [("TYPE_MISMATCH", 1, 15)]


def test_runtime_conformity_check():
    res = run('var y = "a"\nconst x: Int = y')
    assert errs(res.diagnostics) == [("TYPE_MISMATCH", 2, 16)]


def test_static_if_condition():
    assert errs(check("if 1 { 2 }")) == [("TYPE_MISMATCH", 1, 4)]
