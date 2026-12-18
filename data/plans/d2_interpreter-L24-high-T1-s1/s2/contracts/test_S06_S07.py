"""Boundary tests S06 (records) -> S07 (nil, ??, ?.)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_optional_field_on_nil_is_nil():
    res = run("let r = nil\nr?.a")
    assert errors(res.diagnostics) == []
    assert res.value is None


def test_optional_field_on_record_reads_field():
    assert run("let r = {| a: 1 |}\nr?.a").value == 1


def test_optional_field_missing_is_field_error():
    res = run("let r = {| a: 1 |}\nr?.b")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["FIELD"]
    assert (errs[0].line, errs[0].col) == (2, 4)


def test_plain_field_on_nil_is_nil_access_at_dot():
    res = run("let r = nil\nr.a")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["NIL_ACCESS"]
    assert (errs[0].line, errs[0].col) == (2, 2)


def test_coalesce_precedence_and_laziness():
    assert run("nil ?? 1 + 2").value == 3
    res = run("let z = 0\n1 ?? 1 / z")
    assert errors(res.diagnostics) == []
    assert res.value == 1


def test_coalesce_right_associative():
    assert run("nil ?? nil ?? 7").value == 7


def test_nil_record_value_in_printed_form():
    res = run("print({| a: nil |}, nil)")
    assert res.output == ["{a: nil} nil"]
