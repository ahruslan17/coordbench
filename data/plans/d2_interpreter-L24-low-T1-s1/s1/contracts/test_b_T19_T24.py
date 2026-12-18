"""Boundary tests b_T19_T24: formatting import/export."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def fmt(src):
    return cellar.Interpreter().format_source(src)


def test_import_and_export():
    out = fmt('import   "lib";export const a=1\nexport fun f(x){x*2}')
    assert out == 'import "lib"\nexport const a = 1\nexport fun f(x) {\n    x * 2\n}\n'


def test_unknown_module_is_not_a_syntax_error():
    out = fmt('import "nope"')
    assert out == 'import "nope"\n'


def test_formatted_module_still_works():
    lib = fmt("export const answer=40\nexport const two=2")
    res = cellar.Interpreter(files={"lib": lib}).run('import "lib"\nanswer + two')
    assert res.value == 42
