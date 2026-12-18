"""Boundary tests S16 -> S22 (sort with key)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def test_sort_by_key():
    assert run('sort(["bb", "a", "ccc"], |s| len(s))').value == ["a", "bb", "ccc"]


def test_stable_with_key():
    src = 'sort([{| k: 1, v: "a" |}, {| k: 0, v: "b" |}, {| k: 1, v: "c" |}], |r| r.k)'
    assert [r["v"] for r in run(src).value] == ["b", "a", "c"]


def test_key_called_in_list_order():
    res = run("sort([3, 1, 2], |x| { print(x)\nx })")
    assert res.output == ["3", "1", "2"]
    assert res.value == [1, 2, 3]


def test_key_arity():
    res = run("sort([1, 2], |a, b| a)")
    assert [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"] == [("ARITY", 1, 5)]
