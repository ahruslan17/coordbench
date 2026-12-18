"""Boundary tests R05 (records) -> R06 (optional access)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src):
    return tally.Interpreter().run(src)


def errs(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_optional_on_nil_and_record():
    assert run("const r = nil\nr?.a").value is None
    assert run("const r = {| a: 1 |}\nr?.a").value == 1


def test_plain_access_on_nil():
    assert errs(run("const r = nil\nr.a")) == [("NIL_ACCESS", 2, 2)]


def test_optional_missing_field_still_field_error():
    assert errs(run("const r = {| a: 1 |}\nr?.b")) == [("FIELD", 2, 4)]


def test_coalesce_with_optional():
    assert run("const r = nil\nr?.a ?? 7").value == 7
