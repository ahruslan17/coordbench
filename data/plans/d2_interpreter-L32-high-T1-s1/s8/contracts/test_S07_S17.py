"""Boundary tests S07 -> S17 (error records)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def errors(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_catch_record_has_position():
    assert run('try { throw "E1" } catch e { e.line * 100 + e.col }').value == 107


def test_throw_requires_valid_code():
    assert errors(run('throw "bad"')) == [("TYPE_MISMATCH", 1, 1)]
    assert errors(run("throw 5")) == [("TYPE_MISMATCH", 1, 1)]


def test_uncaught_user_error():
    res = run('print(1)\nthrow "MY_ERR"')
    assert errors(res) == [("MY_ERR", 2, 1)]
    assert res.diagnostics[-1].message == "main@2:1"
    assert res.output == ["1"]
    assert res.value is None


def test_catch_runtime_error_code():
    assert run('let r = {| a: 1 |}\ntry { r.b } catch e { e.code }').value == "FIELD"


def test_try_value_without_error():
    assert run("try { 5 } catch e { 0 }").value == 5
