"""Boundary tests R20 -> R22 (overdue report through the dispatcher: ordering and arguments)."""
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import rental  # noqa: E402


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


class FakeClock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


@pytest.fixture
def clock():
    return FakeClock(T(2036, 2, 17, 9, 0))


@pytest.fixture
def svc(clock):
    s = rental.RentalService(clock)
    for i in range(1, 12):
        s.add_item(f"I{i}", "camera", "100000.00")
        s.add_member(f"M{i}", f"Member {i}", "BRONZE")
    return s


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def test_sorted_by_end_then_numeric_id(svc, clock):
    ids = [svc.book("M1", "I1", T(2036, 2, 18, 9, 0), T(2036, 2, 20, 9, 0))]
    for i in range(2, 11):
        ids.append(svc.book(f"M{i}", f"I{i}", T(2036, 2, 18, 9, 0), T(2036, 2, 19, 9, 0)))
    assert ids == [f"B{i}" for i in range(1, 11)]
    cancelled = svc.book("M11", "I11", T(2036, 2, 18, 9, 0), T(2036, 2, 19, 9, 0))
    svc.cancel(cancelled)
    clock.set(T(2036, 2, 18, 9, 0))
    for b in ids:
        svc.pick_up(b)
    clock.set(T(2036, 2, 20, 9, 1))
    assert svc.report("overdue", None) == [f"B{i}" for i in range(2, 11)] + ["B1"]
    svc.return_item("B5")
    assert svc.report("overdue", None) == [f"B{i}" for i in range(2, 11) if i != 5] + ["B1"]


def test_argument_must_be_none(svc):
    assert svc.report("overdue", None) == []
    assert err(svc.report, "overdue", (2036, 2)) == "INVALID_ARGUMENT"
