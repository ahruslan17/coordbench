"""Boundary tests S11 (Imports) -> S12 (Visibility)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def errs(diags):
    return [(d.code, d.file, d.line, d.col) for d in diags if d.severity == "error"]


FILES = {"mod": "export let shown = 7\nlet hidden = 8\nexport fn get() { hidden }"}


def test_public_name():
    assert tally.Interpreter(files=FILES).run('use "mod"\nshown').value == 7


def test_private_name_undefined():
    r = tally.Interpreter(files=FILES).run('use "mod"\nhidden')
    assert errs(r.diagnostics) == [("UNDEFINED", "main", 2, 1)]


def test_private_usable_through_exported_function():
    assert tally.Interpreter(files=FILES).run('use "mod"\nget()').value == 8


def test_no_reexport():
    files = dict(FILES, wrap='use "mod"\nexport let w = shown')
    r = tally.Interpreter(files=files).run('use "wrap"\nw + shown')
    assert errs(r.diagnostics) == [("UNDEFINED", "main", 2, 5)]
