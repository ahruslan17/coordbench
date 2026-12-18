"""Boundary tests S02 (decimal) -> S18 (fmt)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_fmt_dec_half_even():
    assert run("fmt(2.345, 2)").value == "2.34"
    assert run("fmt(2.355, 2)").value == "2.36"
    assert run("fmt(0.5, 0)").value == "0"
    assert run("fmt(1.5, 0)").value == "2"


def test_fmt_dec_grouping_and_sign():
    assert run("fmt(-1234.5, 1)").value == "-1,234.5"
    assert run("fmt(1234567.891, 2)").value == "1,234,567.89"


def test_fmt_pads_dec_scale():
    assert run("fmt(1.5, 3)").value == "1.500"


def test_fmt_negative_places_is_arg():
    res = run("fmt(1, -1)")
    assert [d.code for d in errors(res.diagnostics)] == ["ARG"]


def test_fmt_wrong_type():
    res = run('fmt("1", 2)')
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
