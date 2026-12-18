"""Boundary tests S12 (Visibility) -> S13 (Warnings)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def warns(diags):
    return [(d.code, d.file, d.line, d.col) for d in diags if d.severity == "warning"]


def test_exported_not_unused_private_is():
    files = {"m": "export let a = 1\nlet b = 2"}
    it = tally.Interpreter(files=files)
    assert warns(it.check('use "m"\nprint(1)')) == [("UNUSED_VAR", "m", 2, 5)]


def test_imported_names_not_unused():
    files = {"m": "export let a = 1"}
    assert warns(tally.Interpreter(files=files).check('use "m"')) == []


def test_module_warning_in_run():
    files = {"m": "export let a = 1\nlet b = 2"}
    r = tally.Interpreter(files=files).run('use "m"\na')
    assert r.value == 1
    assert [(d.code, d.file) for d in r.diagnostics] == [("UNUSED_VAR", "m")]
