"""Boundary tests b_S15_S13: mutable cells <-> capture by reference."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_sees_later_assignment():
    assert run("var x = 1\nfunc read() { x }\nx = 2\nread()").value == 2


def test_assignment_inside_function():
    assert run("var x = 1\nfunc bump() { x = x + 1 }\nbump()\nbump()\nx").value == 3


def test_inner_block_var_shadowing():
    assert errs(check("var a = 1\nif true { var a = 2 }")) == [("SHADOWED", 2, 15)]


def test_same_scope_is_redeclared_not_shadowed():
    assert errs(check("var a = 1\nvar a = 2")) == [("REDECLARED", 2, 5)]


def test_function_assigning_captured_const():
    assert errs(check("const k = 1\nfunc f() { k = 2 }")) == [("IMMUTABLE", 2, 12)]
