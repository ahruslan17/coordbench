"""Boundary tests S06 (records) -> S16 (exceptions)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_error_record_shape_and_order():
    res = run('attempt { raise "E1" } rescue e { e }')
    assert errors(res.diagnostics) == []
    assert res.value == {"code": "E1", "line": 1, "col": 11}
    assert list(res.value.keys()) == ["code", "line", "col"]


def test_runtime_error_position_in_record():
    res = run("let z = 0\nattempt { 1 / z } rescue e { e.line * 100 + e.col }")
    assert res.value == 213


def test_missing_field_of_error_record():
    res = run('attempt { raise "E" } rescue e { e.message }')
    assert [d.code for d in errors(res.diagnostics)] == ["FIELD"]


def test_attempt_is_expression():
    res = run("let v = attempt { 5 } rescue e { 0 }\nv")
    assert res.value == 5


def test_uncaught_user_code_becomes_diagnostic():
    res = run('print("a")\nraise "MY_CODE_1"')
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["MY_CODE_1"]
    assert (errs[0].line, errs[0].col) == (2, 1)
    assert res.output == ["a"]
