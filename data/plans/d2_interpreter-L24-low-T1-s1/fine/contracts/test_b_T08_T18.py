"""Boundary tests b_T08_T18: imported functions and module loading."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_imported_function_sees_module_names():
    files = {"lib": "export const base = 40\nexport fun plus(x) { base + x }"}
    res = cellar.Interpreter(files=files).run('import "lib"\nplus(2)')
    assert res.value == 42


def test_module_runs_once_per_run_and_fresh_per_call():
    files = {"lib": 'print("loaded")\nexport const v = 1'}
    interp = cellar.Interpreter(files=files)
    src = 'import "lib"\nimport "lib"\nv'
    r1 = interp.run(src)
    r2 = interp.run(src)
    assert r1.output == ["loaded"] and r2.output == ["loaded"]
    assert r1.value == r2.value == 1


def test_unknown_module_position():
    errs = errors(cellar.Interpreter().check('const a = 1\nprint(a)\n  import "nope"'))
    assert [d.code for d in errs] == ["IMPORT"]
    assert (errs[0].line, errs[0].col) == (3, 10)


def test_cycle_detected():
    files = {"a": 'import "b"', "b": 'import "a"'}
    errs = errors(cellar.Interpreter(files=files).check('import "a"'))
    assert [d.code for d in errs] == ["IMPORT_CYCLE"]
    assert errs[0].file == "b"
    assert (errs[0].line, errs[0].col) == (1, 1)


def test_module_diagnostic_file():
    files = {"bad": "const x = "}
    errs = errors(cellar.Interpreter(files=files).check('import "bad"'))
    assert [d.code for d in errs] == ["SYNTAX"]
    assert errs[0].file == "bad"
