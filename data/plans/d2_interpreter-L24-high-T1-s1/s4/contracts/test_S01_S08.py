"""Boundary tests S01 (core) -> S08 (let / var immutability)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_var_is_assignable():
    res = run("var x = 1\nx = x + 41\nx")
    assert errors(res.diagnostics) == []
    assert res.value == 42


def test_let_assignment_is_immutable_at_target_and_not_run():
    res = run('print("before")\nlet x = 1\n  x = 2')
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["IMMUTABLE"]
    assert (errs[0].line, errs[0].col) == (3, 3)
    assert res.output == []
    assert res.value is None


def test_inner_var_shadows_outer_let():
    res = run("let x = 1\n{\nvar x = 2\nx = 3\nprint(x)\n}\nx")
    assert errors(res.diagnostics) == []
    assert res.output == ["3"]
    assert res.value == 1


def test_assign_undeclared_is_undefined():
    diags = tally.Interpreter().check("y = 1")
    assert [d.code for d in errors(diags)] == ["UNDEFINED"]


def test_var_and_let_same_scope_redeclared():
    diags = tally.Interpreter().check("var x = 1\nlet x = 2\nx")
    errs = errors(diags)
    assert [d.code for d in errs] == ["REDECLARED"]
    assert (errs[0].line, errs[0].col) == (2, 5)
