"""Boundary tests S02 -> S21 (fmt)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def errors(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_dec_formatting():
    assert run("fmt(1234.5, 2)").value == "1'234.50"
    assert run("fmt(2.345, 2)").value == "2.35"
    assert run("fmt(999.995, 2)").value == "1'000.00"
    assert run("fmt(1234567.891, 1)").value == "1'234'567.9"


def test_signs():
    assert run("fmt(-0.5, 0)").value == "-1"
    assert run("fmt(-0.001, 2)").value == "0.00"
    assert run("fmt(-1234567, 0)").value == "-1'234'567"


def test_errors():
    assert errors(run("fmt(1, -1)")) == [("ARG", 1, 1)]
    assert errors(run('fmt("a", 1)')) == [("TYPE_MISMATCH", 1, 1)]
