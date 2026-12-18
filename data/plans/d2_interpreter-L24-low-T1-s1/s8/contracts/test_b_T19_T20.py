"""Boundary tests b_T19_T20: warnings across modules."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


FILES = {"mod": "export const shown = 7\nconst hidden = 8"}


def test_exported_not_unused_private_unused_in_module_file():
    res = cellar.Interpreter(files=FILES).run('import "mod"\nshown')
    assert res.value == 7
    w = [d for d in res.diagnostics if d.severity == "warning"]
    assert [(d.code, d.file, d.line, d.col) for d in w] == [("UNUSED_VAR", "mod", 2, 7)]


def test_imported_names_not_unused():
    res = cellar.Interpreter(files={"m": "export const a = 1"}).run('import "m"\n2')
    assert [d for d in res.diagnostics if d.code == "UNUSED_VAR"] == []


def test_deterministic_across_instances():
    a = cellar.Interpreter(files=FILES).run('import "mod"\nconst z = 1\nshown')
    b = cellar.Interpreter(files=FILES).run('import "mod"\nconst z = 1\nshown')
    key = lambda r: [(d.code, d.file, d.line, d.col, d.severity, d.message) for d in r.diagnostics]
    assert key(a) == key(b)
