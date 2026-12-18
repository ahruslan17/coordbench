"""Boundary tests S09 (static types) -> S10 (generic collection types)."""
import tally


def check(src):
    return [d for d in tally.Interpreter().check(src) if d.severity == "error"]


def test_empty_list_fits_any_list_type():
    res = tally.Interpreter().run("let xs: List[Int] = []\nlen(xs)")
    assert [d for d in res.diagnostics if d.severity == "error"] == []
    assert res.value == 0


def test_first_offending_element_position():
    errs = check('let xs: List[Str] = ["a", 1]')
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (1, 27)


def test_nested_generic_mismatch():
    errs = check('let ys: List[List[Int]] = [[1], ["a"]]')
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]


def test_record_generic_mismatch():
    errs = check('let r: Rec[Int] = {| a: 1, b: "x" |}')
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]


def test_record_generic_ok():
    res = tally.Interpreter().run("let r: Rec[Int] = {| a: 1, b: 2 |}\nr.b")
    assert res.value == 2


def test_inferred_list_type_flows_through_names():
    errs = check('let a = ["x"]\nlet b: List[Int] = a\nb')
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]
    assert (errs[0].line, errs[0].col) == (2, 20)


def test_generic_is_assignable_to_bare():
    res = tally.Interpreter().run("let a: List[Int] = [1]\nlet b: List = a\nlen(b)")
    assert res.value == 1
