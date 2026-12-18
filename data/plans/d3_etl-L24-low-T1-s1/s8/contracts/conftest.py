"""Shared helpers for the boundary tests (run from the repository root)."""
import datetime
import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=datetime.timezone.utc)

    def now(self):
        return self._now

    def set(self, value):
        self._now = value.astimezone(datetime.timezone.utc)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def sn():
    import sensorium
    return sensorium


def report(res):
    return [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report]


def rejects(res):
    return [(x.step, x.source, x.line, x.code) for x in res.rejects]


def reconciled(res):
    return all(x.rows_in == x.rows_used + x.filtered + x.rejected for x in res.report)


def csv_reader(schema, path="a.csv", rid="r", **kw):
    step = {"id": rid, "op": "read_csv", "path": path, "schema": schema}
    step.update(kw)
    return step


def writer(path="out.csv", wid="w", **kw):
    step = {"id": wid, "op": "write_csv", "path": path}
    step.update(kw)
    return step


@pytest.fixture
def h():
    class H:
        pass
    o = H()
    o.report, o.rejects, o.reconciled = report, rejects, reconciled
    o.csv_reader, o.writer = csv_reader, writer
    return o
