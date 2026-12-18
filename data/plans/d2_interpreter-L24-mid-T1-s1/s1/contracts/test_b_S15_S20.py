"""Boundary tests b_S15_S20: scopes/cells/facade <-> imports."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.file, d.line, d.col) for d in diags if d.severity == "error"]


def test_binding_exported_names():
    files = {"lib": "export const answer = 40\nexport const two = 2"}
    assert run('use "lib"\nanswer + two', files).value == 42


def test_module_runs_once_in_order():
    files = {"m": 'print("m")\nexport const v = 1'}
    res = run('print("a")\nuse "m"\nprint("b")\nuse "m"\nv', files)
    assert res.output == ["a", "m", "b"]
    assert res.value == 1


def test_module_cache_is_per_run():
    interp = knob.Interpreter(files={"lib": 'print("loaded")'})
    assert interp.run('use "lib"\n1').output == ["loaded"]
    assert interp.run('use "lib"\n1').output == ["loaded"]


def test_unknown_module():
    assert errs(check('use "nope"')) == [("IMPORT", "main", 1, 5)]


def test_static_error_inside_module_has_module_file():
    files = {"m": "const a = 1\na = 2"}
    assert errs(check('use "m"', files)) == [("IMMUTABLE", "m", 2, 1)]


def test_runtime_error_inside_module_has_module_file():
    files = {"bad": "const z = 0\nexport const q = 1 / z"}
    res = run('use "bad"\nq', files)
    assert errs(res.diagnostics) == [("DIV_ZERO", "bad", 2, 20)]


def test_import_cycle():
    files = {"a": 'use "b"', "b": 'use "a"'}
    assert errs(check('use "a"', files)) == [("IMPORT_CYCLE", "b", 1, 1)]


def test_self_import_cycle():
    assert errs(check('use "a"', {"a": 'use "a"'})) == [("IMPORT_CYCLE", "a", 1, 1)]


def test_imported_names_are_immutable():
    files = {"m": "export var v = 1"}
    assert errs(check('use "m"\nv = 2', files)) == [("IMMUTABLE", "main", 2, 1)]


def test_check_does_not_execute_modules():
    diags = knob.Interpreter(files={"m": 'print("x")'}).check('use "m"')
    assert diags == []
