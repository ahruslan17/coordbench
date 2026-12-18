"""Boundary tests s08_functions -> s12_imports.

Written so that they hold both before and after s13: every name the importer uses is
declared `pub` (s12 already parses the `pub` prefix but still exports everything).
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import cellar  # noqa: E402


def errs(diags):
    return [(d.code, d.file, d.line, d.col) for d in diags if d.severity == "error"]


def test_import_values_and_functions():
    files = {"lib": "pub let answer = 40\npub let two = 2\npub fun add(a, b) { a + b }"}
    interp = cellar.Interpreter(files=files)
    assert interp.run('import "lib"\nanswer + two').value == 42
    assert interp.run('import "lib"\nadd(answer, two)').value == 42


def test_module_runs_once():
    interp = cellar.Interpreter(files={"lib": 'print("loaded")'})
    res = interp.run('import "lib"\nimport "lib"\n1')
    assert res.value == 1 and res.output == ["loaded"]
    # a new run executes the module again (once per run)
    assert interp.run('import "lib"\n2').output == ["loaded"]


def test_exported_function_sees_module_state():
    files = {"counter": "var n = 0\npub fun bump() { n = n + 1\n n }"}
    res = cellar.Interpreter(files=files).run('import "counter"\nbump()\nbump()')
    assert res.value == 2


def test_unknown_module():
    diags = cellar.Interpreter().check('import "nope"')
    assert errs(diags) == [("IMPORT", "main", 1, 8)]


def test_import_cycle_position_and_file():
    files = {"a": 'import "b"', "b": 'let x = 1\nimport "a"'}
    diags = cellar.Interpreter(files=files).check('import "a"')
    assert errs(diags) == [("IMPORT_CYCLE", "b", 2, 1)]


def test_diagnostics_inside_module_carry_module_name():
    files = {"bad": "let y = zzz"}
    res = cellar.Interpreter(files=files).run('import "bad"')
    assert errs(res.diagnostics) == [("UNDEFINED", "bad", 1, 9)]


def test_runtime_error_inside_module():
    files = {"boom": "let z = 1 / 0"}
    res = cellar.Interpreter(files=files).run('print(1)\nimport "boom"')
    assert res.output == ["1"]
    assert errs(res.diagnostics) == [("DIV_ZERO", "boom", 1, 11)]
