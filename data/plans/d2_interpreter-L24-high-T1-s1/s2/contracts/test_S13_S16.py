"""Boundary tests S13 (functions) -> S16 (exceptions / call stack)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_call_stack_message():
    src = 'fun f() {\n  raise "BAD"\n}\nfun g() {\n  f()\n}\ng()'
    res = run(src)
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["BAD"]
    assert (errs[0].line, errs[0].col) == (2, 3)
    assert errs[0].message == "f@2:3 <- g@5:4 <- main@7:2"


def test_top_level_runtime_error_message():
    res = run("let z = 0\n1 / z")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["DIV_ZERO"]
    assert errs[0].message == "main@2:3"


def test_attempt_catches_error_raised_in_callee():
    src = 'fun f(x) { if x > 1 { raise "TOO_BIG" } else { x } }\nattempt { f(5) } rescue e { e.code }'
    assert run(src).value == "TOO_BIG"


def test_stack_restored_after_rescue():
    src = 'fun f() { raise "A" }\nlet c = attempt { f() } rescue e { e.code }\nlet z = 0\n1 / z'
    res = run(src)
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["DIV_ZERO"]
    assert errs[0].message == "main@4:3"


def test_invalid_raise_code_is_type_mismatch():
    res = run('raise "bad"')
    assert [d.code for d in errors(res.diagnostics)] == ["TYPE_MISMATCH"]


def test_depth_limit_not_caught_by_attempt():
    res = run("fun r(n) { r(n + 1) }\nattempt { r(0) } rescue e { 0 }")
    assert [d.code for d in errors(res.diagnostics)] == ["DEPTH_LIMIT"]
