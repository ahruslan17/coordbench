"""Boundary tests S07 (Functions) -> S10 (Sorting)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_key_function():
    assert run("fn neg(x) { -x }\nsort([1, 3, 2], neg)").value == [3, 2, 1]


def test_builtin_key_and_stability():
    assert run('sort(["ccc", "a", "bb", "d"], len)').value == ["a", "d", "bb", "ccc"]


def test_key_called_once_per_element_in_order():
    src = "fn k(x) { print(x)\nx }\nsort([2, 1], k)"
    r = run(src)
    assert r.output == ["2", "1"] and r.value == [1, 2]


def test_key_arity_and_bad_key():
    assert errs(run("fn k(a, b) { a }\nsort([1], k)").diagnostics) == [("ARITY", 2, 5)]
    assert errs(run("sort([1], 5)").diagnostics) == [("TYPE_MISMATCH", 1, 1)]


def test_key_no_value():
    assert errs(run("fn k(x) { print(x) }\nsort([1], k)").diagnostics) == [("TYPE_MISMATCH", 2, 1)]
