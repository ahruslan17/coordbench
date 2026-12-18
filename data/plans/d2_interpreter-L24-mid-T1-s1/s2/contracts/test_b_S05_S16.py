"""Boundary tests b_S05_S16: list values <-> string builtins."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_case_functions_unicode():
    assert run('upper("añb")').value == "AÑB"
    assert run('lower("ÄB")').value == "äb"


def test_trim():
    assert run('trim(" \\t x \\n")').value == "x"


def test_split_keeps_empty_fields():
    assert run('split("a,,b", ",")').value == ["a", "", "b"]
    assert run('split("", ",")').value == [""]
    assert run('len(split("a,b,c", ","))').value == 3


def test_join():
    assert run('join(["a", "b"], "-")').value == "a-b"
    assert run('join([], "-")').value == ""


def test_replace_non_overlapping():
    assert run('replace("aaa", "aa", "b")').value == "ba"


def test_argument_errors_at_function_name():
    assert errs(run('split("a", "")').diagnostics) == [("ARG", 1, 1)]
    assert errs(run('replace("a", "", "b")').diagnostics) == [("ARG", 1, 1)]
    assert errs(run('join([1], ",")').diagnostics) == [("TYPE_MISMATCH", 1, 1)]


def test_arity():
    assert errs(run('upper("a", "b")').diagnostics) == [("ARITY", 1, 6)]
