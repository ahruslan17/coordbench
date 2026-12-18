"""Boundary tests S17 -> S31 (ensure)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def errors(res):
    return [d for d in res.diagnostics if d.severity == "error"]


def test_assert_is_catchable():
    assert run('try { ensure false, "m" } catch e { e.code }').value == "ASSERT"


def test_message_without_frames_inside_function():
    res = run('fun f() { ensure false, "boom" }\nf()')
    err = errors(res)[0]
    assert (err.code, err.line, err.col, err.message) == ("ASSERT", 1, 11, "boom")


def test_message_is_lazy():
    assert run('let n = 0\nensure true, "${1 / n}"\n5').value == 5


def test_non_str_message_and_output_kept():
    assert [(d.code, d.line, d.col) for d in errors(run("ensure false, 1"))] == [("TYPE_MISMATCH", 1, 1)]
    res = run('print(1)\nensure 1 > 2, "no"\nprint(2)')
    assert res.output == ["1"]
    assert [d.code for d in errors(res)] == ["ASSERT"]
