"""Boundary tests S13 (functions) -> S23 (host functions)."""
import tally


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def boom(v):
    raise ValueError("secret-python-text")


def test_host_exception_is_host_error_without_python_text():
    interp = tally.Interpreter()
    interp.register_host("boom", boom, "(Int) -> Int")
    res = interp.run('print("a")\nboom(1)\nprint("b")')
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["HOST_ERROR"]
    assert (errs[0].line, errs[0].col) == (2, 5)
    assert "secret-python-text" not in errs[0].message
    assert res.output == ["a"]


def test_arity_at_paren():
    interp = tally.Interpreter()
    interp.register_host("double", lambda v: v * 2, "(Int) -> Int")
    res = interp.run("double(1, 2)")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["ARITY"]
    assert (errs[0].line, errs[0].col) == (1, 7)


def test_argument_error_prevents_host_call():
    calls = []
    interp = tally.Interpreter()
    interp.register_host("rec", lambda v: calls.append(v) or v, "(Int) -> Int")
    res = interp.run("let z = 0\nrec(1 / z)")
    assert [d.code for d in errors(res.diagnostics)] == ["DIV_ZERO"]
    assert calls == []


def test_host_function_as_value_and_from_tally_function():
    interp = tally.Interpreter()
    interp.register_host("double", lambda v: v * 2, "(Int) -> Int")
    res = interp.run("fun apply(f, x) { f(x) }\napply(double, 4)")
    assert res.value == 8


def test_host_error_caught_by_attempt():
    interp = tally.Interpreter()
    interp.register_host("boom", boom, "(Int) -> Int")
    assert interp.run("attempt { boom(1) } rescue e { e.code }").value == "HOST_ERROR"


def test_host_call_adds_no_frame():
    interp = tally.Interpreter()
    interp.register_host("boom", boom, "(Int) -> Int")
    res = interp.run("fun f() { boom(1) }\nf()")
    errs = errors(res.diagnostics)
    assert errs[0].message == "f@1:15 <- main@2:2"
