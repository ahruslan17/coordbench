"""Boundary tests S23 -> S24 (export visibility)."""
import knob


def errs(diags):
    return [(d.code, d.file, d.line, d.col) for d in diags if d.severity == "error"]


FILES = {
    "mod": "export let a = 1\nlet b = 2",
    "m2": "let c = 3",
    "f": "export fun twice(x) { x * 2 }\nfun hidden() { 0 }",
}


def test_private_name_is_undefined():
    assert errs(knob.Interpreter(files=FILES).check('import "mod"\nb')) == [("UNDEFINED", "main", 2, 1)]


def test_exported_names():
    interp = knob.Interpreter(files=FILES)
    assert interp.run('import "mod"\na').value == 1
    assert interp.run('import "f"\ntwice(4)').value == 8


def test_module_without_export_exposes_all():
    assert knob.Interpreter(files=FILES).run('import "m2"\nc').value == 3


def test_export_placement():
    assert errs(knob.Interpreter().check("if true { export let q = 1 }")) == [("SYNTAX", "main", 1, 11)]
    assert knob.Interpreter().run("export let z = 5\nz").value == 5
