"""Boundary tests s05_immutability -> s16_inputs."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import cellar  # noqa: E402


def run(src, **kw):
    return cellar.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_input_is_global_constant():
    assert run("n + 1", inputs={"n": 41}).value == 42
    assert run("fun f() { n * 2 }\nf()", inputs={"n": 21}).value == 42


def test_assign_to_input_is_immutable():
    res = run("x = 1", inputs={"x": 2})
    assert errs(res.diagnostics) == [("IMMUTABLE", 1, 1)]
    assert res.output == [] and res.value is None


def test_redeclare_input_top_level():
    res = run("let x = 1", inputs={"x": 2})
    assert errs(res.diagnostics) == [("REDECLARED", 1, 5)]


def test_shadow_input_in_block():
    res = run("if true { let x = 1 }", inputs={"x": 2})
    assert errs(res.diagnostics) == [("SHADOWED", 1, 15)]


def test_check_has_no_inputs():
    assert errs(cellar.Interpreter().check("n + 1")) == [("UNDEFINED", 1, 1)]


def test_bool_input_is_bool():
    assert run("if flag { 1 } else { 2 }", inputs={"flag": True}).value == 1
    assert run("flag", inputs={"flag": False}).value is False
