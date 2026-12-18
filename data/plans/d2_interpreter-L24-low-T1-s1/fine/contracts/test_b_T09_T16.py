"""Boundary tests b_T09_T16: static types for records, Fn and attempt."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_rec_and_fn_annotations():
    src = "fun f() { 1 }\nconst g: Fn = f\nconst r: Rec = {| a: 1 |}\nr.a + g()"
    assert cellar.Interpreter().run(src).value == 2


def test_record_to_int_annotation():
    errs = errors(cellar.Interpreter().check("const n: Int = {| a: 1 |}"))
    assert [d.code for d in errs] == ["TYPE_MISMATCH"]


def test_catch_code_is_str():
    src = 'const c: Str = attempt { raise "E" } catch e { e.code }\nc'
    assert cellar.Interpreter().run(src).value == "E"


def test_user_call_result_unknown():
    src = 'fun f() { "s" }\nconst n: Int = f()\nn'
    assert errors(cellar.Interpreter().check(src)) == []
