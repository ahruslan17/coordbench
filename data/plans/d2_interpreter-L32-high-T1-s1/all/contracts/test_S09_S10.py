"""Boundary tests S09 -> S10 (annotated var)."""
import knob


def errors(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_static_mismatch_on_assignment():
    assert errors(knob.Interpreter().check('var x: Int = 1\nx = "a"\nx')) == [("TYPE_MISMATCH", 2, 5)]


def test_runtime_mismatch_on_assignment():
    src = 'var s = "a"\ns = "b"\nvar x: Int = 0\nprint(x)\nx = s'
    res = knob.Interpreter().run(src)
    assert errors(res.diagnostics) == [("TYPE_MISMATCH", 5, 5)]
    assert res.output == ["0"]


def test_annotation_keeps_immutability():
    assert errors(knob.Interpreter().check("let x: Int = 1\nx = 2")) == [("IMMUTABLE", 2, 1)]


def test_annotated_var_update():
    assert knob.Interpreter().run("var c: Int = 1\nc = c + 1\nc").value == 2
