"""Boundary tests s12_imports -> s13_visibility."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import cellar  # noqa: E402

FILES = {"mod": "pub let shown = 7\nlet hidden = 8\npub fun get() { hidden }"}


def errs(diags):
    return [(d.code, d.file, d.line, d.col) for d in diags if d.severity == "error"]


def test_public_name_visible():
    assert cellar.Interpreter(files=FILES).run('import "mod"\nshown').value == 7


def test_private_name_undefined_at_use():
    res = cellar.Interpreter(files=FILES).run('import "mod"\nhidden')
    assert errs(res.diagnostics) == [("UNDEFINED", "main", 2, 1)]


def test_public_function_uses_private_state():
    assert cellar.Interpreter(files=FILES).run('import "mod"\nget()').value == 8


def test_private_name_can_be_declared_by_importer():
    assert cellar.Interpreter(files=FILES).run('import "mod"\nlet hidden = 1\nhidden + shown').value == 8


def test_pub_misuse_is_syntax():
    diags = cellar.Interpreter().check("if true { pub let a = 1 }")
    assert errs(diags) == [("SYNTAX", "main", 1, 11)]


def test_pub_in_main_is_allowed():
    assert cellar.Interpreter().run("pub let a = 3\na").value == 3
