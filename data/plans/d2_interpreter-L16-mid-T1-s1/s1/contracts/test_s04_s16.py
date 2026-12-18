"""Boundary tests s04_lists -> s16_inputs."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import cellar  # noqa: E402


def run(src, **kw):
    return cellar.Interpreter(kw.pop("files", None)).run(src, **kw)


def codes(res):
    return [d.code for d in res.diagnostics]


def test_list_input():
    res = run("print(xs)\nlen(xs)", inputs={"xs": [1, "a", [True]]})
    assert res.output == ['[1, "a", [true]]']
    assert res.value == 3


def test_list_input_roundtrip_value():
    assert run("xs", inputs={"xs": [[1, 2], []]}).value == [[1, 2], []]


def test_bad_elements_rejected():
    for bad in ([1, None], [(1, 2)], [{"a": 1}], (1, 2)):
        assert codes(run("1", inputs={"x": bad})) == ["INPUT"]


def test_self_reference_and_deep_nesting_do_not_raise():
    loop = []
    loop.append(loop)
    assert codes(run("1", inputs={"x": loop})) == ["INPUT"]
    deep = []
    for _ in range(5000):
        deep = [deep]
    assert codes(run("1", inputs={"x": deep})) == ["INPUT"]


def test_oversized_input():
    assert codes(run("1", inputs={"x": [0] * 100001})) == ["INPUT"]
