"""Acceptance tests for D1 (rental). The task configuration (selected requirements, invariants, constants)
is read from task.json: $COORDBENCH_TASK, or ../task.json / ./task.json next to the tests.

Markers:
  @pytest.mark.reqs("R07", "R08")  -> run only if all listed requirements are selected
  @pytest.mark.absent("R17")       -> run only if none of the listed requirements are selected
  @pytest.mark.inv("G1")           -> run only if the invariant is selected
Every test is traceable to requirement/invariant ids through these markers (core tests have none).
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def _load_task() -> dict:
    cands = [os.environ.get("COORDBENCH_TASK"), HERE / "task.json", HERE.parent / "task.json"]
    for c in cands:
        if c and Path(c).is_file():
            return json.loads(Path(c).read_text())
    raise RuntimeError("task.json not found")


TASK = _load_task()
SEL = set(TASK["requirements"])
INV = set(TASK["invariants"])
C = TASK["constants"]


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


class FakeClock:
    def __init__(self, t: datetime):
        self.t = t
        self.calls = 0

    def now(self) -> datetime:
        self.calls += 1
        return self.t

    def set(self, t: datetime) -> None:
        self.t = t

    def advance(self, **kw) -> None:
        self.t = self.t + timedelta(**kw)


@pytest.fixture
def clock():
    from oracle import T0
    return FakeClock(T0)


@pytest.fixture
def svc(clock):
    import rental
    return rental.RentalService(clock)


@pytest.fixture
def DomainError():
    import rental
    return rental.DomainError
