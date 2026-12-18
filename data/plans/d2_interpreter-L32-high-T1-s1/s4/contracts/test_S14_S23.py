"""Boundary tests S14 -> S23 (imports)."""
import knob


def errs(diags):
    return [(d.code, d.file, d.line, d.col) for d in diags if d.severity == "error"]


def test_import_functions_and_values():
    interp = knob.Interpreter(files={"lib": "fun sq(x) { x * x }\nlet k = 3"})
    assert interp.run('import "lib"\nsq(k)').value == 9


def test_import_cycle_position():
    interp = knob.Interpreter(files={"a": 'import "b"', "b": 'import "a"'})
    assert errs(interp.check('import "a"')) == [("IMPORT_CYCLE", "b", 1, 1)]


def test_module_diagnostics_carry_file():
    interp = knob.Interpreter(files={"m": "let x = y"})
    assert errs(interp.check('import "m"')) == [("UNDEFINED", "m", 1, 9)]


def test_module_runs_once():
    interp = knob.Interpreter(files={"lib": 'print("loaded")\nlet v = 1'})
    res = interp.run('import "lib"\nimport "lib"\nv')
    assert res.output == ["loaded"]
    assert res.value == 1


def test_name_clash():
    interp = knob.Interpreter(files={"lib": "let v = 1"})
    assert errs(interp.check('let v = 2\nimport "lib"')) == [("REDECLARED", "main", 2, 8)]


def test_import_only_at_top_level():
    interp = knob.Interpreter(files={"lib": "let v = 1"})
    assert errs(interp.check('if true { import "lib" }')) == [("SYNTAX", "main", 1, 11)]


def test_runtime_error_inside_module():
    interp = knob.Interpreter(files={"m": "let z = 0\nlet q = 1 / z"})
    res = interp.run('import "m"')
    assert errs(res.diagnostics) == [("DIV_ZERO", "m", 2, 11)]
