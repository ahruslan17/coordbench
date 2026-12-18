"""Boundary tests S01 (core) -> S19 (imports)."""
import tally


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_unknown_module_is_import_at_string():
    errs = errors(tally.Interpreter().check('let a = 1\nuse "nope"\na'))
    assert [d.code for d in errs] == ["IMPORT"]
    assert (errs[0].line, errs[0].col) == (2, 5)


def test_module_runs_once_at_first_import_in_order():
    interp = tally.Interpreter(files={"lib": 'print("lib")'})
    res = interp.run('print("a")\nuse "lib"\nprint("b")\nuse "lib"\n1')
    assert errors(res.diagnostics) == []
    assert res.output == ["a", "lib", "b"]
    assert res.value == 1


def test_module_runs_again_in_a_new_run():
    interp = tally.Interpreter(files={"lib": 'print("lib")'})
    assert interp.run('use "lib"').output == ["lib"]
    assert interp.run('use "lib"').output == ["lib"]


def test_import_cycle_reported_at_closing_use():
    files = {"a": 'use "b"', "b": 'print(1)\nuse "a"'}
    diags = tally.Interpreter(files=files).check('use "a"')
    errs = errors(diags)
    assert [d.code for d in errs] == ["IMPORT_CYCLE"]
    assert errs[0].file == "b"
    assert (errs[0].line, errs[0].col) == (2, 1)


def test_syntax_error_inside_module_carries_module_name():
    diags = tally.Interpreter(files={"m": "let x = = 1"}).check('use "m"')
    errs = errors(diags)
    assert [d.code for d in errs] == ["SYNTAX"]
    assert errs[0].file == "m"
    assert (errs[0].line, errs[0].col) == (1, 9)


def test_runtime_error_inside_module_carries_module_name():
    files = {"m": "let z = 0\nprint(1 / z)"}
    res = tally.Interpreter(files=files).run('use "m"')
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["DIV_ZERO"]
    assert errs[0].file == "m"
    assert (errs[0].line, errs[0].col) == (2, 9)
