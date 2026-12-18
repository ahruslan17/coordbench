"""Boundary tests b_S05_S10: lists/strings <-> for/while loops and limits."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_for_over_list():
    assert run("var t = 0\nfor x in [1, 2, 3] { t = t + x }\nt").value == 6


def test_for_over_string():
    assert run('var s = ""\nfor c in "abc" { s = c + s }\ns').value == "cba"


def test_break_in_for():
    src = "var n = 0\nfor x in [1, 2, 3, 4] {\nif x == 3 { break }\nn = n + x\n}\nn"
    assert run(src).value == 3


def test_iteration_order_of_side_effects():
    assert run("for x in [1, 2] { print(x) }").output == ["1", "2"]


def test_for_over_int_is_type_mismatch():
    res = run("const k = 5\nfor x in k { x }")
    assert errs(res.diagnostics) == [("TYPE_MISMATCH", 2, 10)]


def test_size_limit_in_loop():
    res = run("var xs = [0]\nwhile true { xs = xs + xs }")
    assert errs(res.diagnostics) == [("SIZE_LIMIT", 2, 19)]


def test_step_limit_stops_infinite_loop():
    res = run("var i = 0\nwhile true { i = i + 1 }")
    assert [d.code for d in res.diagnostics] == ["STEP_LIMIT"]
    assert res.value is None


def test_loop_has_no_value():
    assert run("for x in [1] { x }").value is None
