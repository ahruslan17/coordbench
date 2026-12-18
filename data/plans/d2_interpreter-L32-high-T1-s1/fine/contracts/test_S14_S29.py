"""Boundary tests S14 -> S29 (host functions as callables)."""
import knob


def make():
    interp = knob.Interpreter()
    interp.register_host("double", lambda v: v * 2, "(Int) -> Int")
    return interp


def errors(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_named_argument_is_arity():
    assert errors(make().run("double(x = 1)")) == [("ARITY", 1, 7)]


def test_not_traced():
    res = make().run("double(2)", trace=True)
    assert res.value == 4
    assert res.trace == []


def test_host_function_is_a_value():
    assert make().run("let f = double\nf(2)").value == 4
    assert make().run("print(double)").output == ["<fn double>"]


def test_known_to_checker():
    assert [d for d in make().check("double(1)") if d.severity == "error"] == []


def test_exception_does_not_escape():
    interp = knob.Interpreter()

    def boom(v):
        raise RuntimeError("x")

    interp.register_host("boom", boom, "(Int) -> Int")
    res = interp.run('print("a")\nboom(1)')
    assert res.output == ["a"]
    assert errors(res) == [("HOST_ERROR", 2, 5)]
