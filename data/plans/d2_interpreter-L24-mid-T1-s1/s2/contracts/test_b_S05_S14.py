"""Boundary tests b_S05_S14: list values <-> map / filter / reduce."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_map_filter_reduce():
    assert run("map([1, 2, 3], |x| x + 1)").value == [2, 3, 4]
    assert run("filter([1, 2, 3, 4], |x| x % 2 == 0)").value == [2, 4]
    assert run("reduce([1, 2, 3], |a, b| a + b, 0)").value == 6


def test_reduce_is_left_fold():
    assert run('reduce(["a", "b", "c"], |acc, x| acc + x, "")').value == "abc"


def test_reduce_empty_returns_init():
    assert run("reduce([], |a, b| a + b, 0)").value == 0


def test_builtin_as_callback():
    assert run('map(["a", "bc"], len)').value == [1, 2]


def test_filter_requires_bool():
    assert errs(run("filter([1], |x| x)").diagnostics) == [("TYPE_MISMATCH", 1, 1)]


def test_map_on_non_list():
    assert errs(run("const n = 1\nmap(n, |x| x)").diagnostics) == [("TYPE_MISMATCH", 2, 1)]


def test_callbacks_in_order_and_no_value():
    res = run("map([1, 2], |x| print(x))")
    assert res.output == ["1"]
    assert errs(res.diagnostics) == [("NO_VALUE", 1, 1)]
