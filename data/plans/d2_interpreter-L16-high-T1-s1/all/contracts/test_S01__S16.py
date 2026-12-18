"""Boundary tests S01 (core) -> S16 (Assertions)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_pass_has_no_value():
    r = run('ensure 1 < 2, "ok"')
    assert r.value is None and errs(r.diagnostics) == []


def test_failure_continues_execution():
    r = run('ensure false, "boom"\nprint("after")\n7')
    assert r.output == ["after"] and r.value == 7
    d = [x for x in r.diagnostics if x.severity == "error"]
    assert [(x.code, x.message, x.line, x.col) for x in d] == [("ASSERT", "boom", 1, 1)]


def test_non_bool_condition():
    r = run('ensure 1, "m"')
    assert errs(r.diagnostics) == [("TYPE_MISMATCH", 1, 1)]


def test_multiple_asserts_then_runtime_error():
    r = run('ensure false, "a"\nensure false, "b"\n[1][5]')
    assert errs(r.diagnostics) == [("ASSERT", 1, 1), ("ASSERT", 2, 1), ("INDEX", 3, 4)]
    assert r.value is None


def test_message_must_be_string():
    assert errs(run("ensure false, 5").diagnostics) == [("TYPE_MISMATCH", 1, 15)]
