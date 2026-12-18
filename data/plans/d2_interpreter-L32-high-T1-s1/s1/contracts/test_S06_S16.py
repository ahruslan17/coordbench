"""Boundary tests S06 -> S16 (map / filter / reduce)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def errors(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_filter_and_reduce():
    assert run("filter([1, 2, 3, 4], |x| x % 2 == 0)").value == [2, 4]
    assert run("reduce([1, 2, 3], |acc, x| acc * 10 + x, 0)").value == 123
    assert run("map([], |x| x)").value == []


def test_filter_requires_bool():
    assert errors(run("filter([1], |x| x)")) == [("TYPE_MISMATCH", 1, 1)]


def test_wrong_argument_type():
    assert errors(run("map(1, |x| x)")) == [("TYPE_MISMATCH", 1, 1)]


def test_callback_arity_at_builtin_paren():
    assert errors(run("map([1], |a, b| a)")) == [("ARITY", 1, 4)]


def test_callbacks_in_list_order():
    res = run("map([1, 2], |x| { print(x)\nx })")
    assert res.output == ["1", "2"]
    assert res.value == [1, 2]
