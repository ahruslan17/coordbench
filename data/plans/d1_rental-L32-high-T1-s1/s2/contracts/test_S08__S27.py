"""Boundary tests S08 -> S27 (overdue report uses the grace period)."""
from datetime import datetime, timezone

import pytest

import rental

UTC = timezone.utc


def dt(*a):
    return datetime(*a, tzinfo=UTC)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


@pytest.fixture
def clock():
    return Clock(dt(2031, 2, 13, 9))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def _three(svc, clock):
    for i in (3, 4, 5):
        svc.add_item(f"I{i}", "camera", "100000.00")
        svc.add_member(f"M{i}", f"Member {i}", "GOLD")
    b3 = svc.book("M3", "I3", dt(2031, 2, 14, 9), dt(2031, 2, 16, 9))
    b4 = svc.book("M4", "I4", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    b5 = svc.book("M5", "I5", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    clock.set(dt(2031, 2, 14, 9))
    for b in (b3, b4, b5):
        svc.pick_up(b)
    return b3, b4, b5


def test_gold_grace_boundary(svc, clock):
    b3, b4, b5 = _three(svc, clock)
    clock.set(dt(2031, 2, 16, 9))
    assert svc.report("overdue", None) == []
    clock.set(dt(2031, 2, 16, 9, 1))
    assert svc.report("overdue", None) == [b4, b5]


def test_sorted_by_end_then_id_and_return_removes(svc, clock):
    b3, b4, b5 = _three(svc, clock)
    clock.set(dt(2031, 2, 17, 9, 1))
    assert svc.report("overdue", None) == [b4, b5, b3]
    svc.return_item(b4)
    assert svc.report("overdue", None) == [b5, b3]


def test_bronze_grace(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    clock.set(dt(2031, 2, 14, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 2, 15, 10))
    assert svc.report("overdue", None) == []
    clock.set(dt(2031, 2, 15, 10, 1))
    assert svc.report("overdue", None) == [bid]


def test_argument_must_be_none(svc):
    assert code_of(svc.report, "overdue", (2031, 2)) == "INVALID_ARGUMENT"
