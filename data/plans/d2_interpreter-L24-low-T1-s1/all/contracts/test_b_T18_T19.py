"""Boundary tests b_T18_T19: only exported names are imported."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


FILES = {"mod": "export const shown = 7\nconst hidden = 8\nexport fun get() { hidden }"}


def test_exported_value_and_function():
    res = cellar.Interpreter(files=FILES).run('import "mod"\nshown + get()')
    assert res.value == 15


def test_private_name_undefined_in_importer():
    res = cellar.Interpreter(files=FILES).run('import "mod"\nhidden')
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["UNDEFINED"]
    assert errs[0].file == "main"
    assert (errs[0].line, errs[0].col) == (2, 1)


def test_export_inside_block_is_syntax():
    errs = errors(cellar.Interpreter().check("if true { export const a = 1 }"))
    assert [d.code for d in errs] == ["SYNTAX"]
    assert (errs[0].line, errs[0].col) == (1, 11)
