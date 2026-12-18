"""Boundary tests S06 -> S18 (string functions with lists)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def errors(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_split_keeps_empty_fields():
    assert run('split("a,,b", ",")').value == ["a", "", "b"]
    assert run('split("", ",")').value == [""]


def test_split_empty_separator():
    assert errors(run('split("a", "")')) == [("ARG", 1, 1)]


def test_join_requires_strings():
    assert errors(run('join([1], ",")')) == [("TYPE_MISMATCH", 1, 1)]
    assert run('join(split("a-b", "-"), "+")').value == "a+b"


def test_replace_and_trim():
    assert run('replace("aaa", "aa", "b")').value == "ba"
    assert errors(run('replace("a", "", "b")')) == [("ARG", 1, 1)]
    assert run('trim(" \\tx\\n ")').value == "x"


def test_unicode_case_and_arity():
    assert run('lower("ÀB")').value == "àb"
    assert errors(run('upper("a", "b")')) == [("ARITY", 1, 6)]
