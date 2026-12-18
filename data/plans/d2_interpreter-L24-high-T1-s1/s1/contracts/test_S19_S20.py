"""Boundary tests S19 (imports) -> S20 (visibility)."""
import tally


def errors(diags):
    return [d for d in diags if d.severity == "error"]


FILES = {"mod": "export let shown = 7\nlet hidden = 8\nfun h() { hidden * 2 }\nexport fun twice() { h() }"}


def test_exported_value_and_function():
    res = tally.Interpreter(files=FILES).run('use "mod"\nshown + twice()')
    assert errors(res.diagnostics) == []
    assert res.value == 23


def test_private_value_is_undefined():
    errs = errors(tally.Interpreter(files=FILES).check('use "mod"\nhidden'))
    assert [d.code for d in errs] == ["UNDEFINED"]
    assert (errs[0].line, errs[0].col) == (2, 1)
    assert errs[0].file == "main"


def test_private_function_is_undefined():
    errs = errors(tally.Interpreter(files=FILES).check('use "mod"\nh()'))
    assert [d.code for d in errs] == ["UNDEFINED"]


def test_export_not_at_top_level_is_syntax():
    errs = errors(tally.Interpreter().check("{\n  export let a = 1\n}"))
    assert [d.code for d in errs] == ["SYNTAX"]
    assert (errs[0].line, errs[0].col) == (2, 3)


def test_imported_names_are_immutable():
    errs = errors(tally.Interpreter(files={"m": "export var v = 1"}).check('use "m"\nv = 2'))
    assert [d.code for d in errs] == ["IMMUTABLE"]
