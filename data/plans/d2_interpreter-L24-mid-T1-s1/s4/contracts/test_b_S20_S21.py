"""Boundary tests b_S20_S21: module export selection <-> visibility."""
import knob

MOD = {"mod": "export const shown = 7\nconst hidden = 8"}


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_exported_visible():
    assert run('use "mod"\nshown', MOD).value == 7


def test_private_is_undefined():
    assert errs(run('use "mod"\nhidden', MOD).diagnostics) == [("UNDEFINED", 2, 1)]


def test_private_assignment_is_undefined():
    assert errs(check('use "mod"\nhidden = 1', MOD)) == [("UNDEFINED", 2, 1)]


def test_importer_may_reuse_private_name():
    assert run('use "mod"\nconst hidden = 1\nhidden', MOD).value == 1


def test_export_uses_private_internally():
    files = {"m": "const base = 40\nexport const answer = base + 2"}
    assert run('use "m"\nanswer', files).value == 42


def test_exported_var():
    files = {"m": "export var a = 1\nvar b = 2"}
    assert run('use "m"\na', files).value == 1
    assert errs(check('use "m"\nb', files)) == [("UNDEFINED", 2, 1)]


def test_export_only_at_top_level():
    assert errs(check("if true { export const a = 1 }")) == [("SYNTAX", 1, 11)]
