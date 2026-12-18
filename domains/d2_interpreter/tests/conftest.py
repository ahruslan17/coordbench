"""Acceptance tests for D2 (mini-language interpreter).

The task configuration (selected requirements, invariants, constants) is read from ``task.json``:
``$COORDBENCH_TASK``, or ``./task.json`` / ``../task.json`` next to the tests.  The package under test is
imported lazily by the ``pkg`` fixture, so collection works in a repository that has no implementation yet.

Markers:
  @pytest.mark.reqs("R07", "R08")  -> run only if all listed requirements are selected
  @pytest.mark.absent("R17")       -> run only if none of the listed requirements are selected
  @pytest.mark.inv("G1")           -> run only if the invariant is selected
Every test is traceable to requirement/invariant ids through these markers (core tests have none).

Fixtures:
  pkg    -- the imported package named ``C["pkg"]`` (``tally``, ``cellar``, ``knob`` or ``quill``)
  interp -- a fresh ``Interpreter()``
  run    -- ``run(src, **kw)``: maps canonical keywords and calls ``interp.run``
  check  -- ``check(src, **kw)``: maps canonical keywords and calls ``interp.check``
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
for _p in (HERE, HERE.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def _load_task() -> dict:
    cands = [os.environ.get("COORDBENCH_TASK"), HERE / "task.json", HERE.parent / "task.json"]
    for c in cands:
        if c and Path(c).is_file():
            return json.loads(Path(c).read_text())
    raise RuntimeError("task.json not found")


def _load_formulas():
    """Load ``formulas.py`` under a private module name: next to the domain (source tree) or next to the
    tests (a built task copies it into ``hidden/``)."""
    for p in (HERE.parent / "formulas.py", HERE / "formulas.py"):
        if p.is_file():
            spec = importlib.util.spec_from_file_location("d2_formulas", p)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise RuntimeError("formulas.py not found")


TASK = _load_task()
SEL = set(TASK["requirements"])
INV = set(TASK["invariants"])
C = TASK["constants"]

_F = _load_formulas()
RULES = _F.Rules(C, SEL)


def pytest_configure(config):
    for m in ("reqs(*ids): needs all requirements", "absent(*ids): needs none of the requirements",
              "inv(*ids): needs the invariants"):
        config.addinivalue_line("markers", m)


def pytest_collection_modifyitems(config, items):
    keep, drop = [], []
    for it in items:
        ok = True
        for m in it.iter_markers("reqs"):
            ok &= all(r in SEL for r in m.args)
        for m in it.iter_markers("absent"):
            ok &= not any(r in SEL for r in m.args)
        for m in it.iter_markers("inv"):
            ok &= all(g in INV for g in m.args)
        (keep if ok else drop).append(it)
    if drop:
        config.hook.pytest_deselected(items=drop)
        items[:] = keep


@pytest.fixture
def pkg():
    return importlib.import_module(C["pkg"])


@pytest.fixture
def interp(pkg):
    return pkg.Interpreter()


@pytest.fixture
def run(interp):
    def _run(source: str, **kw):
        return interp.run(RULES.mapped(source), **kw)

    return _run


@pytest.fixture
def check(interp):
    def _check(source: str, **kw):
        return interp.check(RULES.mapped(source), **kw)

    return _check
