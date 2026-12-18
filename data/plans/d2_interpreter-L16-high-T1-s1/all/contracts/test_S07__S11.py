"""Boundary tests S07 (Functions) -> S11 (Imports)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def errs(diags):
    return [(d.code, d.file, d.line, d.col) for d in diags if d.severity == "error"]


def test_exported_function_uses_module_state():
    files = {"cnt": "export let n = 0\nexport fn bump() { n = n + 1\nn }"}
    r = tally.Interpreter(files=files).run('use "cnt"\nbump()\nbump()')
    assert r.value == 2


def test_error_inside_imported_function_has_module_file():
    files = {"m": "export fn zero() { 0 }\nexport fn f() { 1 / zero() }"}
    r = tally.Interpreter(files=files).run('use "m"\nf()')
    assert errs(r.diagnostics) == [("DIV_ZERO", "m", 2, 19)]


def test_ret_at_module_top_level():
    files = {"m": "ret 1"}
    assert errs(tally.Interpreter(files=files).check('use "m"')) == [("SYNTAX", "m", 1, 1)]
