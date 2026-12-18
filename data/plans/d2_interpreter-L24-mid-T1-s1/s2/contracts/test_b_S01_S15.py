"""Boundary tests b_S01_S15: scopes/assignment <-> var/const mutability."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_var_assignment():
    assert run("var x = 1\nx = 2\nx").value == 2


def test_var_assigned_from_inner_block():
    assert run("var x = 1\nif true { x = 5 }\nx").value == 5


def test_const_assignment_is_immutable():
    assert errs(check("const x = 1\nx = 2")) == [("IMMUTABLE", 2, 1)]


def test_const_assignment_in_block():
    assert errs(check("const x = 1\nif true { x = 2 }")) == [("IMMUTABLE", 2, 11)]


def test_undeclared_assignment():
    assert errs(check("y = 1")) == [("UNDEFINED", 1, 1)]


def test_var_redeclared():
    assert errs(check("var a = 1\nconst a = 2")) == [("REDECLARED", 2, 7)]


def test_static_error_prevents_execution():
    res = run('print(1)\nconst x = 1\nx = 2')
    assert res.output == []
    assert res.value is None
    assert [d.code for d in res.diagnostics] == ["IMMUTABLE"]
