"""Acceptance tests for D3 (declarative ETL pipeline engine).

The task configuration (selected requirements, invariants, constants) is read from ``task.json``:
``$COORDBENCH_TASK``, or ``./task.json`` / ``../task.json`` next to the tests.  The package under test is
imported lazily by the ``pkg`` fixture, so collection works in a repository that has no implementation yet.

Markers:
  @pytest.mark.reqs("R07", "R08")  -> run only if all listed requirements are selected
  @pytest.mark.absent("R17")       -> run only if none of the listed requirements are selected
  @pytest.mark.inv("G1")           -> run only if the invariant is selected
Every test is traceable to requirement/invariant ids through these markers (core tests have none).

Fixtures:
  pkg    -- the imported package named ``C["pkg"]`` (``ledgerline``, ``sensorium`` or ``freightflow``)
  clock  -- a ``FakeClock`` whose ``now()`` is a timezone-aware UTC datetime (``set``/``advance`` available)
  make   -- ``make(definition, state=None)`` -> a fresh ``Pipeline`` over the injected clock
  csv    -- ``csv(rows, header, delim=",")``: a CSV input file built with RFC 4180 minimal quoting
"""
from __future__ import annotations

import datetime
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
            spec = importlib.util.spec_from_file_location("d3_formulas", p)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise RuntimeError("formulas.py not found")


TASK = _load_task()
SEL = set(TASK["requirements"])
INV = set(TASK["invariants"])
C = TASK["constants"]

_F = _load_formulas()
# Formulas branch on both requirements and invariants (G2 decides the meaning of a naive timestamp).
RULES = _F.Rules(C, SEL | INV)
ALL = SEL | INV

_DEFAULT_NOW = datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=datetime.timezone.utc)


class FakeClock:
    """The only time source of the engine: ``now()`` is a timezone-aware UTC datetime."""

    def __init__(self, now: datetime.datetime | None = None):
        self._now = now.astimezone(datetime.timezone.utc) if now else _DEFAULT_NOW

    def now(self) -> datetime.datetime:
        return self._now

    def set(self, value: datetime.datetime) -> None:
        if value.tzinfo is None:
            raise ValueError("the clock must be timezone-aware")
        self._now = value.astimezone(datetime.timezone.utc)

    def advance(self, **delta) -> None:
        self._now += datetime.timedelta(**delta)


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
def clock():
    return FakeClock()


@pytest.fixture
def make(clock, pkg):
    def _make(definition: dict, state=None):
        if state is None:
            return pkg.Pipeline(definition, clock)
        return pkg.Pipeline(definition, clock, state)

    return _make


@pytest.fixture
def csv():
    def _csv(rows, header=None, delim: str = ","):
        return RULES.csv(rows, header, delim=delim)

    return _csv
