"""Boundary tests R01 (facade) -> R12 (imports). Module sources use `pub` so they stay valid after R13."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def diag(d):
    return (d.code, d.file, d.line, d.col)


def test_binding_and_run_once():
    files = {"lib": "pub const answer = 40\npub const two = 2"}
    assert tally.Interpreter(files=files).run('import "lib"\nanswer + two').value == 42
    res = tally.Interpreter(files={"lib": 'print("loaded")'}).run('import "lib"\nimport "lib"\n1')
    assert res.value == 1 and res.output == ["loaded"]


def test_unknown_module():
    diags = tally.Interpreter().check('import "nope"')
    assert [diag(d) for d in diags] == [("IMPORT", "main", 1, 8)]


def test_cycle():
    files = {"a": 'import "b"', "b": 'import "a"'}
    diags = tally.Interpreter(files=files).check('import "a"')
    assert [diag(d) for d in diags if d.severity == "error"] == [("IMPORT_CYCLE", "b", 1, 1)]


def test_module_static_error_has_module_file():
    diags = tally.Interpreter(files={"m": "pub const x = y"}).check('import "m"')
    assert [diag(d) for d in diags] == [("UNDEFINED", "m", 1, 15)]


def test_check_does_not_execute_and_runs_are_fresh():
    interp = tally.Interpreter(files={"lib": 'print("loaded")'})
    assert [d for d in interp.check('import "lib"') if d.severity == "error"] == []
    assert interp.run('import "lib"').output == ["loaded"]
    assert interp.run('import "lib"').output == ["loaded"]
