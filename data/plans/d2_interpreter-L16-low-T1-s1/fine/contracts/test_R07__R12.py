"""Boundary tests R07 (functions) -> R12 (imports)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def test_imported_function_call():
    interp = tally.Interpreter(files={"m": "pub fun f(a) { a * 2 }"})
    assert interp.run('import "m"\nf(4)').value == 8


def test_error_inside_imported_function_uses_module_file():
    interp = tally.Interpreter(files={"m": "pub const z = 0\npub fun f() { 1 / z }"})
    res = interp.run('import "m"\nf()')
    [d] = [d for d in res.diagnostics if d.severity == "error"]
    assert (d.code, d.file, d.line, d.col) == ("DIV_ZERO", "m", 2, 17)


def test_imported_function_sees_module_state():
    src = "pub const n = 5\npub fun get() { n }"
    assert tally.Interpreter(files={"m": src}).run('import "m"\nget()').value == 5
