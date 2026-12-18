"""Boundary tests b_S08_S12: checker/types/evaluator <-> functions."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_call_defaults_named():
    assert run("func add(a, b) { a + b }\nadd(2, 3)").value == 5
    assert run("func inc(x, d = 1) { x + d }\ninc(4)").value == 5
    assert run("func inc(x, d = 1) { x + d }\ninc(5, d = 2)").value == 7


def test_default_refers_to_earlier_param_each_call():
    assert run("func f(a, b = a + 1) { b }\nf(1) + f(10)").value == 13


def test_arity_errors_at_paren():
    base = "func f(a) { a }\n"
    for call in ["f(1, 2)", "f(b = 1)", "f(1, a = 2)", "f()"]:
        assert errs(run(base + call).diagnostics) == [("ARITY", 2, 2)], call


def test_positional_after_named_is_syntax():
    assert errs(check("func f(a, b) { a }\nf(a = 1, 2)")) == [("SYNTAX", 2, 10)]


def test_return_and_return_outside():
    assert run("func f(x) { if x > 0 { return 1 }\n0 }\nf(5) + f(-5)").value == 1
    assert errs(check("return 1")) == [("SYNTAX", 1, 1)]


def test_recursion_and_depth_limit():
    src = "func d(n) { if n == 0 { 0 } else { 1 + d(n - 1) } }\n"
    assert run(src + "d(99)").value == 99
    assert [d.code for d in run(src + "d(100)").diagnostics] == ["DEPTH_LIMIT"]


def test_depth_limit_position():
    res = run("func r(n) { r(n + 1) }\nr(0)")
    assert errs(res.diagnostics) == [("DEPTH_LIMIT", 1, 13)]


def test_printed_form_and_value_kind():
    assert run("func add(a, b) { a + b }\nprint(add)").output == ["<fn add>"]


def test_call_non_function():
    assert errs(run("const k = 1\nk(2)").diagnostics) == [("TYPE_MISMATCH", 2, 2)]


def test_function_name_is_immutable():
    assert errs(check("func f() { 1 }\nf = 2")) == [("IMMUTABLE", 2, 1)]


def test_arguments_left_to_right_and_stop_on_error():
    res = run('func p(a, b) { 0 }\np(print("a"), print("b"))')
    assert res.output == ["a"]
    assert errs(res.diagnostics) == [("NO_VALUE", 2, 3)]


def test_fn_type_annotation():
    assert errs(check("func f() { 1 }\nconst g: Fn = f")) == []
    assert errs(check("func f() { 1 }\nconst g: Int = f")) == [("TYPE_MISMATCH", 2, 16)]
