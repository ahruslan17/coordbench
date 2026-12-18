"""Thin expected-value helpers for the D2 acceptance tests.

The formulas live in ``formulas.Rules``; this module only adapts them to the objects the public API returns
(``RunResult``, ``Diagnostic``) and keeps the assertions short.  No reference implementation is used here.
"""
from __future__ import annotations

from decimal import Decimal

from conftest import RULES

R = RULES
INT_MIN = -(2 ** 63)
INT_MAX = 2 ** 63 - 1

_UNSET = object()


# ------------------------------------------------------------------ diagnostics

def errors(res) -> list:
    return [d for d in res.diagnostics if d.severity == "error"]


def warnings(res) -> list:
    return [d for d in res.diagnostics if d.severity == "warning"]


def codes(res) -> list[str]:
    return [d.code for d in errors(res)]


def warn_codes(res) -> list[str]:
    return [d.code for d in warnings(res)]


def points(res) -> list[tuple[str, int, int]]:
    return [(d.code, d.line, d.col) for d in errors(res)]


def first(res):
    errs = errors(res)
    assert errs, f"expected an error diagnostic, got {points(res)} output={res.output!r}"
    return errs[0]


def pos(src: str, needle: str, nth: int = 0) -> tuple[int, int]:
    """1-based position of ``needle`` in the mapped program text."""
    return R.pos(src, needle, nth)


# ------------------------------------------------------------------ result assertions

def ok(res, value=_UNSET, output=None, vtype=_UNSET):
    """Assert that the run reported no error (warnings allowed) and, optionally, its value/output/type."""
    errs = errors(res)
    assert not errs, (f"unexpected errors {points(res)} "
                      f"output={res.output!r} messages={[d.message for d in errs]}")
    if value is not _UNSET:
        assert res.value == value, f"value {res.value!r} != {value!r}"
    if vtype is not _UNSET:
        assert type(res.value) is vtype, f"value type {type(res.value).__name__} != {vtype.__name__}"
    if output is not None:
        assert res.output == list(output), f"output {res.output!r} != {list(output)!r}"
    return res


def err(res, code: str, src: str | None = None, needle: str | None = None, nth: int = 0):
    """Assert that the first error diagnostic has ``code`` (and optionally an exact position)."""
    errs = errors(res)
    assert errs, f"expected {code}, no error; output={res.output!r} diagnostics={points(res)}"
    d = errs[0]
    assert d.code == code, (f"expected {code}, got {d.code} at {d.line}:{d.col} "
                            f"(all: {points(res)}; messages={[x.message for x in errs]})")
    if needle is not None:
        assert src is not None, "needle given without src"
        assert (d.line, d.col) == pos(src, needle, nth), \
            f"{code} at {d.line}:{d.col}, expected {pos(src, needle, nth)} ({needle!r})"
    return d


def err_codes(res, *expected: str):
    got = codes(res)
    assert got == list(expected), f"error codes {got} != {list(expected)}"


def no_error(res):
    assert not errors(res), f"unexpected errors {points(res)}"
    return res


# ------------------------------------------------------------------ small value helpers

def dec(text: str) -> Decimal:
    """A ``Dec`` with the scale written in ``text``."""
    return R.dec(text)


def show(v) -> str:
    return R.show(v)


def nested(v) -> str:
    return R.show_nested(v)


def line(*values) -> str:
    return R.line(*values)


def run_ok(run, src: str, **kw):
    """``run`` + :func:`ok`, returning the result (convenience for value-only checks)."""
    return ok(run(src, **kw))


def out(*lines: str) -> list[str]:
    return list(lines)
