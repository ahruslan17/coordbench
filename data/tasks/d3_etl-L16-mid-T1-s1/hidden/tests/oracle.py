"""Thin expected-value helpers for the D3 acceptance tests.

The formulas live in ``formulas.Rules``; this module only adapts them to the objects the public API returns
(``RunResult``, ``StepReport``, ``Reject``) and keeps the assertions short.  No reference implementation is
used here.
"""
from __future__ import annotations

import csv as _csv
import importlib
import io

from conftest import C, RULES

R = RULES

_UNSET = object()


def error_class():
    """The package's ``PipelineError`` (imported lazily, like the ``pkg`` fixture)."""
    return importlib.import_module(C["pkg"]).PipelineError


# ------------------------------------------------------------------ issues

def codes(issues) -> list[str]:
    return [i.code for i in issues]


def has_code(issues, code: str) -> bool:
    return any(i.code == code for i in issues)


def issue(issues, code: str, step=_UNSET):
    """The first issue with ``code``; optionally assert its ``step`` id."""
    found = [i for i in issues if i.code == code]
    assert found, f"expected issue {code}, got {codes(issues)}"
    if step is not _UNSET:
        assert found[0].step == step, f"{code}.step {found[0].step!r} != {step!r}"
    return found[0]


def validate_codes(pipeline) -> list[str]:
    return codes(pipeline.validate())


def run_issues(pipeline, inputs=None) -> list:
    """``run`` must raise ``PipelineError`` and expose the ``validate()`` issues."""
    try:
        pipeline.run({} if inputs is None else inputs)
    except error_class() as exc:
        return list(exc.issues)
    raise AssertionError("run() did not raise PipelineError")


def run_result(pipeline, inputs):
    """Run and return the result, also when R22 turns a high reject ratio into ``TOO_MANY_REJECTS``.

    R22 does not change which rows are rejected, only how they are reported (``PipelineError.result``).
    """
    try:
        return pipeline.run(inputs)
    except error_class() as exc:
        issues = list(getattr(exc, "issues", []))
        if "TOO_MANY_REJECTS" in codes(issues) and hasattr(exc, "result"):
            return exc.result
        raise


# ------------------------------------------------------------------ result access

def report_tuples(result) -> list[tuple]:
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected)
            for r in result.report]


def step_report(result, step_id: str):
    for r in result.report:
        if r.step == step_id:
            return r
    raise AssertionError(f"no report row for {step_id!r}: {[r.step for r in result.report]}")


def counters(result, step_id: str) -> tuple:
    """``(rows_in, rows_out, rows_used, filtered, rejected)`` of one step."""
    r = step_report(result, step_id)
    return (r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected)


def output(result, path: str = "out.csv") -> str:
    assert path in result.outputs, f"no output {path!r}: {sorted(result.outputs)}"
    return result.outputs[path]


def reject_tuples(result, step_id: str | None = None) -> list[tuple]:
    return [(r.step, r.source, r.line, r.code) for r in result.rejects
            if step_id is None or r.step == step_id]


def reject_codes(result, step_id: str | None = None) -> list[str]:
    return [r.code for r in result.rejects if step_id is None or r.step == step_id]


def reject_lines(result, step_id: str | None = None) -> list[int]:
    return [r.line for r in result.rejects if step_id is None or r.step == step_id]


def reject_detail(result, code: str) -> str:
    found = [r.detail for r in result.rejects if r.code == code]
    assert found, f"no reject {code}: {[(r.code, r.detail) for r in result.rejects]}"
    return found[0]


def assert_no_rejects(result) -> None:
    assert not result.rejects, f"unexpected rejects {[ (r.step, r.line, r.code) for r in result.rejects ]}"


def warning_tuples(result) -> list[tuple]:
    """``(step, source, line, rule)`` of every R21 warning, in report order."""
    return [(w.step, w.source, w.line, w.rule) for w in result.warnings]


def quality(result, step_id: str | None = None):
    """``RunResult.quality`` (R23) of one step, or the whole mapping."""
    return result.quality if step_id is None else result.quality[step_id]


# ------------------------------------------------------------------ CSV text helpers

def rows(text: str, delim: str = ",") -> list[list[str]]:
    """Parse CSV text with the standard library (expected-output inspection only)."""
    return list(_csv.reader(io.StringIO(text), delimiter=delim))


def lines(text: str) -> list[str]:
    """Non-empty physical lines of a file."""
    return [ln for ln in text.split("\n") if ln != ""]


def data_rows(text: str, delim: str = ",") -> list[list[str]]:
    return rows(text, delim)[1:]


def sorted_lines(text: str) -> list[str]:
    return sorted(ln for ln in text.split("\n") if ln != "")


# ------------------------------------------------------------------ definition helpers

def step(step_id: str, op: str, **params) -> dict:
    d = {"id": step_id, "op": op}
    d.update(params)
    return d


def defn(*steps) -> dict:
    return {"steps": list(steps)}


def reader(step_id: str, path: str, schema: dict | None = None, **params) -> dict:
    if schema is None:
        schema = {}
    return step(step_id, "read_csv", path=path, schema=schema, **params)


def writer(step_id: str, path: str = "out.csv", **params) -> dict:
    return step(step_id, "write_csv", path=path, **params)


def select_step(step_id: str, columns, input=_UNSET, **params) -> dict:
    if input is not _UNSET:
        params["input"] = input
    return step(step_id, "select", columns=list(columns), **params)


def filter_step(step_id: str, where: dict, input=_UNSET) -> dict:
    params = {"where": where}
    if input is not _UNSET:
        params["input"] = input
    return step(step_id, "filter", **params)


def cond(col: str, op: str, value) -> dict:
    return {"col": col, "op": op, "value": value}
