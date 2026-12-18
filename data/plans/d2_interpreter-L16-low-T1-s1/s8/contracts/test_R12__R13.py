"""Boundary tests R12 (imports) -> R13 (visibility)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402

FILES = {"mod": "pub const shown = 7\nconst hidden = 8"}


def test_public_visible():
    assert tally.Interpreter(files=FILES).run('import "mod"\nshown').value == 7


def test_private_undefined_static():
    res = tally.Interpreter(files=FILES).run('import "mod"\nprint(1)\nhidden')
    d = [x for x in res.diagnostics if x.severity == "error"][0]
    assert (d.code, d.line, d.col) == ("UNDEFINED", 3, 1)
    assert res.output == []


def test_private_used_inside_module():
    files = {"m": "const k = 2\npub fun dbl(x) { x * k }"}
    assert tally.Interpreter(files=files).run('import "m"\ndbl(5)').value == 10


def test_pub_not_top_level():
    diags = tally.Interpreter().check("if true { pub const a = 1 }")
    assert [(d.code, d.line, d.col) for d in diags] == [("SYNTAX", 1, 11)]
