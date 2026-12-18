"""Boundary tests S01 (core) -> S11 (Imports)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def errs(diags):
    return [(d.code, d.file, d.line, d.col) for d in diags if d.severity == "error"]


def test_binding_and_run_once():
    it = tally.Interpreter(files={"lib": 'print("loaded")\nexport let answer = 40\nexport let two = 2'})
    r = it.run('use "lib"\nuse "lib"\nanswer + two')
    assert r.value == 42 and r.output == ["loaded"]
    r2 = it.run('use "lib"\nanswer')
    assert r2.output == ["loaded"]  # once per run, again in a new run


def test_unknown_module():
    assert errs(tally.Interpreter().check('use "nope"')) == [("IMPORT", "main", 1, 5)]


def test_cycle_reported_at_closing_use():
    it = tally.Interpreter(files={"a": 'use "b"', "b": 'use "a"'})
    assert errs(it.check('use "a"')) == [("IMPORT_CYCLE", "b", 1, 1)]


def test_module_errors_carry_module_file():
    it = tally.Interpreter(files={"bad": "let x = \n"})
    ds = errs(it.check('use "bad"'))
    assert ds and ds[0][0] == "SYNTAX" and ds[0][1] == "bad"


def test_runtime_error_in_module():
    it = tally.Interpreter(files={"m": 'print("a")\nlet z = [1][3]'})
    r = it.run('use "m"\n1')
    assert r.output == ["a"] and r.value is None
    assert errs(r.diagnostics) == [("INDEX", "m", 2, 12)]
