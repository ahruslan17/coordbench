"""Boundary tests b_T06_T11: string functions producing/consuming lists."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_split_keeps_empty_fields():
    run = cellar.Interpreter().run
    assert run('split("", ",")').value == [""]
    assert run('split("a,,b", ",")').value == ["a", "", "b"]


def test_join_and_replace_and_trim():
    run = cellar.Interpreter().run
    assert run('join(split("a-b-c", "-"), "+")').value == "a+b+c"
    assert run('replace("aaa", "aa", "b")').value == "ba"
    assert run('trim("\\t x \\n")').value == "x"
    assert run('lower("ÀB")').value == "àb"


def test_empty_separator_is_arg_at_name():
    res = cellar.Interpreter().run('const s = "x"\nprint(s)\n  split(s, "")')
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["ARG"]
    assert (errs[0].line, errs[0].col) == (3, 3)


def test_join_non_str_element_is_type_mismatch():
    res = cellar.Interpreter().run('join(["a", 1], ",")')
    assert [d.code for d in errors(res.diagnostics)] == ["TYPE_MISMATCH"]
