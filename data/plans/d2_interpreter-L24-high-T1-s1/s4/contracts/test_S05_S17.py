"""Boundary tests S05 (lists) -> S17 (string functions)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_split_keeps_empty_fields():
    assert run('split("a,,b", ",")').value == ["a", "", "b"]
    assert run('split("", ",")').value == [""]


def test_split_empty_separator_is_arg():
    res = run('split("a", "")')
    assert [d.code for d in errors(res.diagnostics)] == ["ARG"]


def test_join_list_of_strings():
    assert run('join(["x", "y", "z"], "")').value == "xyz"
    assert run('join(split("a-b", "-"), "+")').value == "a+b"


def test_join_rejects_non_string_elements():
    res = run('join([1, 2], ",")')
    assert [d.code for d in errors(res.diagnostics)] == ["TYPE_MISMATCH"]


def test_trim_upper_lower_replace():
    assert run('trim(" \\t hi \\n")').value == "hi"
    assert run('lower("ÀB")').value == "àb"
    assert run('replace("aaa", "aa", "b")').value == "ba"


def test_replace_empty_old_is_arg():
    res = run('replace("abc", "", "x")')
    assert [d.code for d in errors(res.diagnostics)] == ["ARG"]
