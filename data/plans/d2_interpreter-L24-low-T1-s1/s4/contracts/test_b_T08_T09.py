"""Boundary tests b_T08_T09: exceptions, records and the call stack message."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_catch_user_error_record():
    run = cellar.Interpreter().run
    assert run('attempt { raise "E" } catch e { e.code }').value == "E"
    assert run('attempt { raise "E_2" } catch e { e.line * 100 + e.col }').value == 111


def test_catch_runtime_error():
    src = "fun f(x) { 10 / x }\nattempt { f(0) } catch e { e.code }"
    assert cellar.Interpreter().run(src).value == "DIV_ZERO"


def test_invalid_user_code_is_type_mismatch():
    res = cellar.Interpreter().run('fun f(c) { raise c }\nattempt { f("bad") } catch e { e.code }')
    assert res.value == "TYPE_MISMATCH"


def test_uncaught_stack_message():
    src = 'fun f() {\n    raise "BOOM"\n}\nfun g() {\n    f()\n}\nprint("x")\ng()'
    res = cellar.Interpreter().run(src)
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["BOOM"]
    assert (errs[0].line, errs[0].col) == (2, 5)
    assert errs[0].message == "f@2:5 <- g@5:6 <- main@8:2"
    assert res.output == ["x"]
    assert res.value is None


def test_limits_not_catchable():
    src = 'fun f(n) { f(n + 1) }\nattempt { f(0) } catch e { e.code }'
    res = cellar.Interpreter().run(src)
    assert [d.code for d in errors(res.diagnostics)] == ["DEPTH_LIMIT"]


def test_record_value_and_print():
    res = cellar.Interpreter().run('const r = {| a: 1, b: "x" |}\nprint(r)\nr')
    assert res.output == ['{| a: 1, b: "x" |}']
    assert res.value == {"a": 1, "b": "x"}
