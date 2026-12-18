"""Boundary tests b_S17_S19: rounding helper <-> fmt."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_spec_examples():
    assert run("fmt(1234567, 2)").value == "1'234'567.00"
    assert run("fmt(-1234, 0)").value == "-1'234"
    assert run("fmt(5, 2)").value == "5.00"


def test_half_even_rounding_and_carry():
    assert run("fmt(2.345, 2)").value == "2.34"
    assert run("fmt(999.995, 2)").value == "1'000.00"
    assert run("fmt(1234.5, 0)").value == "1'234"


def test_grouping_boundaries():
    assert run("fmt(100, 0)").value == "100"
    assert run("fmt(1000, 0)").value == "1'000"
    assert run("fmt(-1234567.891, 1)").value == "-1'234'567.9"


def test_rounded_zero_has_no_sign():
    assert run("fmt(-0.004, 2)").value == "0.00"


def test_int_min_formats():
    assert run("fmt(-9223372036854775807 - 1, 0)").value == "-9'223'372'036'854'775'808"


def test_errors():
    assert errs(run("fmt(5, -1)").diagnostics) == [("ARG", 1, 1)]
    assert errs(run('fmt("a", 1)').diagnostics) == [("TYPE_MISMATCH", 1, 1)]
