"""Boundary tests S08 (immutability) -> S24 (inputs)."""
import tally


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_assign_to_input_is_immutable():
    res = tally.Interpreter().run("let a = 1\n  x = a", inputs={"x": 2})
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["IMMUTABLE"]
    assert (errs[0].line, errs[0].col) == (2, 3)
    assert res.value is None


def test_input_readable():
    res = tally.Interpreter().run("n + 1", inputs={"n": 41})
    assert res.value == 42


def test_bool_input_stays_bool():
    res = tally.Interpreter().run("flag and true", inputs={"flag": True})
    assert res.value is True


def test_input_visible_in_module():
    interp = tally.Interpreter(files={"m": "export let doubled = base * 2"})
    res = interp.run('use "m"\ndoubled', inputs={"base": 5})
    assert errors(res.diagnostics) == []
    assert res.value == 10


def test_out_of_range_int_input_rejected():
    res = tally.Interpreter().run("1", inputs={"big": 2 ** 63})
    assert [d.code for d in res.diagnostics] == ["INPUT"]
