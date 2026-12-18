"""Boundary tests S03 (Lists) -> S15 (Inputs)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def codes(r):
    return [d.code for d in r.diagnostics]


def test_list_input():
    assert run("len(xs)", inputs={"xs": [1, 2]}).value == 2
    assert run("xs", inputs={"xs": [[1], ["a"]]}).value == [[1], ["a"]]


def test_list_input_not_aliased():
    data = [3, 1]
    run("push(xs, 5)", inputs={"xs": data})
    assert data == [3, 1]


def test_invalid_list_inputs():
    assert codes(run("1", inputs={"t": (1,)})) == ["INPUT"]
    assert codes(run("1", inputs={"t": [1, object()]})) == ["INPUT"]
    assert codes(run("1", inputs={"t": [0] * 10001})) == ["INPUT"]
