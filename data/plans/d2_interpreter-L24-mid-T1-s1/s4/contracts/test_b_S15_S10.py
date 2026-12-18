"""Boundary tests b_S15_S10: mutability/static checker <-> loops."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_while_with_var_counter():
    src = "var i = 0\nvar total = 0\nwhile i < 3 { total = total + i\ni = i + 1 }\ntotal"
    assert run(src).value == 3


def test_continue():
    src = "var i = 0\nvar n = 0\nwhile i < 5 {\ni = i + 1\nif i == 3 { continue }\nn = n + 1\n}\nn"
    assert run(src).value == 4


def test_loop_variable_is_immutable():
    assert errs(check("for x in [1] { x = 2 }")) == [("IMMUTABLE", 1, 16)]


def test_break_continue_outside_loop():
    assert errs(check("break")) == [("SYNTAX", 1, 1)]
    assert errs(check("if true { continue }")) == [("SYNTAX", 1, 11)]


def test_checker_syntax_mixed_with_other_static_errors_in_order():
    assert errs(check("const a = 1\na = 2\nbreak")) == [("IMMUTABLE", 2, 1), ("SYNTAX", 3, 1)]


def test_non_bool_while_condition():
    res = run("var i = 1\nwhile i { i = 0 }")
    assert errs(res.diagnostics) == [("TYPE_MISMATCH", 2, 7)]


def test_step_limit():
    res = run("var i = 0\nwhile i < 100000 { i = i + 1 }")
    assert [d.code for d in res.diagnostics] == ["STEP_LIMIT"]
