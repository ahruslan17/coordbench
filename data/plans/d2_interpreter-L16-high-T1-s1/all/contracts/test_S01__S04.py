"""Boundary tests S01 (core checker) -> S04 (Static types)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def check(src):
    return tally.Interpreter().check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_declared_mismatch_position():
    assert errs(check("let z: Int = true")) == [("TYPE_MISMATCH", 1, 14)]


def test_operator_mismatch_at_operator():
    assert errs(check('1 + "a"')) == [("TYPE_MISMATCH", 1, 3)]


def test_if_condition_static():
    assert errs(check("if 1 { 2 }")) == [("TYPE_MISMATCH", 1, 4)]


def test_reassigned_variable_is_unknown():
    assert errs(check('let x = 1\nx = "a"\nx + 1')) == []


def test_static_error_blocks_run():
    r = run('print(1)\n1 + true')
    assert r.output == [] and r.value is None
    assert errs(r.diagnostics) == [("TYPE_MISMATCH", 2, 3)]


def test_annotated_assignment_checked():
    assert errs(check("let x: Int = 1\nx = true")) == [("TYPE_MISMATCH", 2, 5)]


def test_check_never_raises():
    for src in ["let x: = 1", "let x: Nope = 1", "let : Int"]:
        ds = check(src)
        assert ds and all(d.severity == "error" for d in ds)
