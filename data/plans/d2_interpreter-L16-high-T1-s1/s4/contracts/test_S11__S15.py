"""Boundary tests S11 (Imports) -> S15 (Inputs)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def errs(diags):
    return [(d.code, d.file, d.line, d.col) for d in diags if d.severity == "error"]


def test_inputs_visible_in_modules():
    files = {"m": "export fn twice() { n * 2 }"}
    r = tally.Interpreter(files=files).run('use "m"\ntwice()', inputs={"n": 21})
    assert r.value == 42


def test_module_assigning_input_is_immutable():
    files = {"m": "n = 1"}
    r = tally.Interpreter(files=files).run('use "m"', inputs={"n": 2})
    assert errs(r.diagnostics) == [("IMMUTABLE", "m", 1, 1)]


def test_main_assigning_input():
    r = tally.Interpreter().run("x = 1", inputs={"x": 2})
    assert errs(r.diagnostics) == [("IMMUTABLE", "main", 1, 1)]


def test_input_error_skips_static_checks():
    r = tally.Interpreter().run('use "nope"', inputs={"x": object()})
    assert [d.code for d in r.diagnostics] == ["INPUT"]
