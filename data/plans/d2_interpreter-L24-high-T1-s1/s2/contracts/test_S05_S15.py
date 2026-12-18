"""Boundary tests S05 (lists) -> S15 (lambdas, map/filter/reduce)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_map_filter_reduce():
    assert run("map([1, 2, 3], |x| x * 10)").value == [10, 20, 30]
    assert run("filter([1, 2, 3, 4], |x| x % 2 == 0)").value == [2, 4]
    assert run('reduce(["a", "b", "c"], |acc, s| acc + s, "")').value == "abc"


def test_map_on_empty_list():
    assert run("map([], |x| x)").value == []


def test_map_processes_left_to_right_and_stops_on_error():
    res = run('map([1, 0, 2], |x| { print(x)\n10 / x })')
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["DIV_ZERO"]
    assert res.output == ["1", "0"]


def test_filter_requires_bool_result():
    res = run("filter([1, 2], |x| x)")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 7)


def test_map_with_non_list_is_type_mismatch():
    res = run("map(5, |x| x)")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 4)


def test_input_list_unchanged():
    res = run("let xs = [1, 2]\nlet ys = map(xs, |x| x + 1)\nprint(xs, ys)")
    assert res.output == ["[1, 2] [2, 3]"]
